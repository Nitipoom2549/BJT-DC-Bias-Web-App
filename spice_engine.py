"""Real ngspice integration for one reference CE voltage-divider amplifier.

This module is the engineering boundary for Lab 4: it validates form values,
builds a single fixed-topology netlist, runs the ngspice console binary in a
batch subprocess, parses the ASCII raw output, and returns plain Python data.
It deliberately contains no Flask/HTTP code and no analytical bias equations —
all results come from ngspice.

Current derivation (documented because ngspice reports node voltages, not
device currents in the raw file):

    IC(mA) = (VCC - VC) / RC(kohm)
    IE(mA) = VE / RE(kohm)

Those identities are the usual ohm's-law relations on RC and RE; the operating
point voltages themselves are read from the raw ``Operating Point`` section.
"""

from __future__ import annotations

import cmath
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

ANALYSES = ("dc", "ac", "transient")

SIM_DEFAULTS = {
    "vcc": 12.0,
    "r1_k": 100.0,
    "r2_k": 22.0,
    "rc_k": 2.2,
    "re_k": 1.0,
    "rl_k": 10.0,
    "cin_uf": 10.0,
    "cout_uf": 10.0,
    "amp_mv": 10.0,
    "freq_khz": 1.0,
    "analysis": "dc",
}

MODEL = ".model QNPN NPN(IS=1E-14 BF=200 BR=0.1 VAF=100)"

# Tunable limits, exposed so tests and callers can see the contract.
TIMEOUT_S = 30
MAX_AC_POINTS = 120
MAX_TRAN_POINTS = 240
LOG_CHARS = 1500
NO_CROSSING = "not determined in sweep range"
AC_REFERENCE_HZ = 1000.0

NON_NUMERIC_MESSAGE = "ต้องเป็นตัวเลข เช่น 12 หรือ 2.2"
NON_FINITE_MESSAGE = "ต้องเป็นจำนวนจริงที่มีค่าจำกัด"
POSITIVE_MESSAGE = "ต้องมากกว่า 0"
INVALID_ANALYSIS_MESSAGE = "การวิเคราะห์ไม่ถูกต้อง (เลือก dc, ac หรือ transient)"
ENGINE_MISSING_MESSAGE = (
    "ไม่พบโปรแกรม ngspice กรุณาติดตั้งหรือระบุตำแหน่งด้วย NGSPICE_PATH"
)

# ASCII-only: float() accepts Thai/Arabic-Indic digits, which we do not want
# in a netlist field.
_NUMBER_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_VERSION_PATTERN = re.compile(r"ngspice-[0-9]+(?:\.[0-9]+)*")

# internal key -> (Thai label, lower bound, upper bound or None, unit)
_NUMBER_FIELDS = {
    "vcc": ("VCC", 1.0, 48.0, "V"),
    "r1_k": ("R1", 0.0, None, "kΩ"),
    "r2_k": ("R2", 0.0, None, "kΩ"),
    "rc_k": ("RC", 0.0, None, "kΩ"),
    "re_k": ("RE", 0.0, None, "kΩ"),
    "rl_k": ("RL", 0.0, None, "kΩ"),
    "cin_uf": ("CIN", 0.0, None, "µF"),
    "cout_uf": ("COUT", 0.0, None, "µF"),
    "amp_mv": ("แอมพลิจูด", 0.1, 5000.0, "mV"),
    "freq_khz": ("ความถี่", 1e-3, 1e5, "kHz"),
}

_FORM_KEYS = {
    "vcc": "vcc",
    "r1": "r1_k",
    "r2": "r2_k",
    "rc": "rc_k",
    "re": "re_k",
    "rl": "rl_k",
    "cin": "cin_uf",
    "cout": "cout_uf",
    "amp_mv": "amp_mv",
    "freq_khz": "freq_khz",
    "analysis": "analysis",
}

# Errors are reported with the form field names so the page can highlight them.
_FORM_KEY_FOR_ERROR = {internal: form for form, internal in _FORM_KEYS.items()}

_PLOT_OP = "Operating Point"
_PLOT_AC = "AC Analysis"
_PLOT_TRAN = "Transient Analysis"


class SimInputError(Exception):
    """Raised when submitted form values are missing, invalid or unsafe."""

    def __init__(self, errors: Mapping[str, str]) -> None:
        self.errors: dict[str, str] = dict(errors)
        super().__init__("; ".join(self.errors.values()))


class SpiceRunError(Exception):
    """Raised when ngspice is missing, fails, times out, or returns bad data."""


def _validate_values(values: Mapping[str, object]) -> dict[str, float | str]:
    """Normalize and validate values; only validated numbers reach the netlist."""
    try:
        source = dict(values)
    except (TypeError, ValueError) as exc:
        raise SimInputError({"form": "ข้อมูลที่ส่งมาไม่ถูกต้อง"}) from exc

    normalized: dict[str, float | str] = {}
    errors: dict[str, str] = {}

    for key, (label, low, high, unit) in _NUMBER_FIELDS.items():
        raw = source.get(key, SIM_DEFAULTS[key])
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            raw = SIM_DEFAULTS[key]
        text = str(raw).strip()
        if _NUMBER_PATTERN.fullmatch(text) is None:
            errors[key] = NON_NUMERIC_MESSAGE
            continue
        try:
            number = float(text)
        except ValueError:
            errors[key] = NON_NUMERIC_MESSAGE
            continue
        if not math.isfinite(number):
            errors[key] = NON_FINITE_MESSAGE
            continue
        if low == 0.0 and high is None:
            if number <= 0.0:
                errors[key] = POSITIVE_MESSAGE
                continue
        elif not (low <= number <= high):
            errors[key] = f"ต้องอยู่ในช่วง {low:g}–{high:g} {unit}"
            continue
        normalized[key] = number

    raw_analysis = source.get("analysis", SIM_DEFAULTS["analysis"])
    analysis = str(raw_analysis or SIM_DEFAULTS["analysis"]).strip().lower()
    if analysis not in ANALYSES:
        errors["analysis"] = INVALID_ANALYSIS_MESSAGE
    else:
        normalized["analysis"] = analysis

    if errors:
        raise SimInputError(errors)
    return normalized


def parse_sim_inputs(form: Mapping[str, str]) -> dict:
    """Parse a submitted form into validated SI-ish values for run_simulation.

    Resistances arrive in kΩ, capacitors in µF, amplitude as peak mV, and
    frequency in kHz. Missing or blank fields fall back to SIM_DEFAULTS.
    Every invalid field is collected in ``SimInputError.errors`` so the page
    can show all of them at once.
    """
    submitted: dict[str, object] = {}
    for form_key, key in _FORM_KEYS.items():
        if form_key in form:
            submitted[key] = form[form_key]
    try:
        return _validate_values(submitted)
    except SimInputError as exc:
        raise SimInputError({
            _FORM_KEY_FOR_ERROR.get(key, key): message
            for key, message in exc.errors.items()
        }) from exc


def _spice_number(value: float, suffix: str = "") -> str:
    """Format a validated float as a SPICE numeric literal with optional scale."""
    return f"{value:.10g}{suffix}"


def _build_netlist(values: Mapping[str, float | str]) -> str:
    """Build the one fixed reference CE amplifier netlist from validated values."""
    amp_v = float(values["amp_mv"]) / 1000.0
    freq_hz = float(values["freq_khz"]) * 1000.0
    analysis = values["analysis"]

    lines = [
        "* Lab 4 CE voltage-divider amplifier (ngspice reference)",
        "* IC(mA) = (VCC - VC)/RC(kohm); IE(mA) = VE/RE(kohm)",
        f"VCC vcc 0 DC {_spice_number(float(values['vcc']))}",
        (
            f"VIN vin 0 DC 0 AC {_spice_number(amp_v)} "
            f"SIN(0 {_spice_number(amp_v)} {_spice_number(freq_hz)})"
        ),
        f"R1 vcc base {_spice_number(float(values['r1_k']), 'k')}",
        f"R2 base 0 {_spice_number(float(values['r2_k']), 'k')}",
        f"RC vcc collector {_spice_number(float(values['rc_k']), 'k')}",
        f"RE emitter 0 {_spice_number(float(values['re_k']), 'k')}",
        "Q1 collector base emitter 0 QNPN",
        f"CIN vin base {_spice_number(float(values['cin_uf']), 'u')}",
        f"COUT collector vout {_spice_number(float(values['cout_uf']), 'u')}",
        f"RL vout 0 {_spice_number(float(values['rl_k']), 'k')}",
        MODEL,
        ".op",
    ]
    if analysis == "ac":
        lines.append(".ac dec 20 10 10Meg")
    elif analysis == "transient":
        # TSTEP must be > 0: ngspice 47 rejects `.tran 0 5m 0 1u`.
        lines.append(".tran 1u 5m 0")
    lines.append(".end")
    return "\n".join(lines) + "\n"


def find_ngspice() -> str | None:
    """Locate the ngspice console binary without relying on the current PATH."""
    candidates: list[Path] = []

    env_path = os.environ.get("NGSPICE_PATH", "").strip().strip('"')
    if env_path:
        candidates.append(Path(env_path).expanduser())

    for name in ("ngspice", "ngspice_con"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))

    home = Path.home()
    folders = (
        home / "AppData/Local/Programs/Spice64/bin",
        Path("C:/Spice64/bin"),
        Path("C:/Program Files/Spice64/bin"),
        Path("C:/Program Files (x86)/Spice64/bin"),
        Path("C:/Program Files/ngspice/bin"),
        Path("/usr/bin"),
        Path("/usr/local/bin"),
    )
    for folder in folders:
        for name in ("ngspice_con.exe", "ngspice.exe", "ngspice_con", "ngspice"):
            candidates.append(folder / name)

    for candidate in candidates:
        if candidate.is_dir():
            for name in ("ngspice_con.exe", "ngspice.exe", "ngspice_con", "ngspice"):
                nested = candidate / name
                if nested.is_file():
                    return str(nested)
        elif candidate.is_file():
            return str(candidate)
    return None


def _extract_version(*texts: object) -> str:
    """Find a version such as ``ngspice-47`` in raw/log/stdout text."""
    for text in texts:
        match = _VERSION_PATTERN.search(str(text or ""))
        if match:
            return match.group(0)
    return "ngspice (version unknown)"


def _parse_raw_text(text: str) -> list[dict]:
    """Parse a ngspice ASCII raw file into a list of plot sections.

    Each section has ``plotname``, ``flags``, ``variables`` (lower-case names)
    and ``points`` (one list of values per point). Complex flags produce
    ``complex`` values; real flags produce ``float`` values.
    """
    sections: list[dict] = []
    current: dict | None = None
    mode: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("Title:"):
            current = {
                "headers": {},
                "variables": [],
                "tokens": [],
            }
            sections.append(current)
            mode = None
            continue
        if current is None:
            continue
        if line.startswith("Variables:"):
            mode = "variables"
            continue
        if line.startswith("Values:"):
            mode = "values"
            continue
        if mode is None:
            if ":" in line:
                key, value = line.split(":", 1)
                current["headers"][key.strip()] = value.strip()
            continue
        if mode == "variables":
            parts = [part.strip() for part in raw_line.split("\t") if part.strip()]
            if len(parts) >= 2:
                current["variables"].append(parts[1].lower())
            continue
        # Values rows: an optional point index followed by N tab-separated
        # values. Flatten all tokens and group them by the declared counts.
        current["tokens"].extend(
            token.strip() for token in raw_line.split("\t") if token.strip()
        )

    return [_finalize_section(section) for section in sections]


def _finalize_section(section: dict) -> dict:
    headers = section["headers"]
    plotname = headers.get("Plotname", "")
    flags = headers.get("Flags", "").lower()
    try:
        count_vars = int(headers.get("No. Variables", ""))
        count_points = int(headers.get("No. Points", ""))
    except ValueError as exc:
        raise SpiceRunError("ไฟล์ raw ของ ngspice ไม่ระบุจำนวนตัวแปรหรือจุดข้อมูล") from exc

    variables = section["variables"]
    tokens = section["tokens"]
    if len(variables) != count_vars:
        raise SpiceRunError(
            f"ไฟล์ raw ของ ngspice มีตัวแปร {len(variables)} ตัว แต่ระบุไว้ {count_vars} ตัว"
        )
    expected = count_points * (count_vars + 1)
    if len(tokens) != expected:
        raise SpiceRunError(
            f"ไฟล์ raw ของ ngspice ({plotname}) มีข้อมูลไม่ครบ "
            f"(ได้ {len(tokens)} ค่า ต้องการ {expected} ค่า)"
        )

    points: list[list[complex | float]] = []
    offset = 0
    for _ in range(count_points):
        index_token = tokens[offset]
        offset += 1
        if not index_token.lstrip("+-").isdigit():
            raise SpiceRunError("ไฟล์ raw ของ ngspice มีเลขลำดับจุดข้อมูลไม่ถูกต้อง")
        row: list[complex | float] = []
        for _variable in variables:
            token = tokens[offset]
            offset += 1
            try:
                if flags == "complex":
                    real_text, sep, imag_text = token.partition(",")
                    if not sep:
                        raise ValueError("missing imaginary part")
                    row.append(complex(float(real_text), float(imag_text)))
                else:
                    row.append(float(token))
            except ValueError as exc:
                raise SpiceRunError(
                    f"ไฟล์ raw ของ ngspice มีค่าไม่ถูกต้อง: {token}"
                ) from exc
        points.append(row)

    return {
        "plotname": plotname,
        "flags": flags,
        "variables": variables,
        "points": points,
    }


def _section_by_plotname(sections: list[dict], plotname: str) -> dict:
    for section in sections:
        if section["plotname"].lower() == plotname.lower():
            return section
    raise SpiceRunError(f"ไม่พบข้อมูล {plotname} ในไฟล์ raw ของ ngspice")


def _values_for(section: dict, name: str) -> list[complex | float]:
    variable = name.lower()
    if variable not in section["variables"]:
        raise SpiceRunError(
            f"ไม่พบตัวแปร {name} ในข้อมูล {section['plotname']} ของ ngspice"
        )
    index = section["variables"].index(variable)
    return [point[index] for point in section["points"]]


def _real(value: complex | float, label: str) -> float:
    number = value.real if isinstance(value, complex) else float(value)
    if not math.isfinite(number):
        raise SpiceRunError(f"ngspice ให้ค่า {label} ที่เกินขอบเขตตัวเลข")
    return number


def _r6(value: float) -> float:
    """Round to six significant figures for compact, stable display."""
    return float(f"{value:.6g}")


def _downsample(items: list, limit: int) -> list:
    """Keep at most ``limit`` items, preserving first, last and order."""
    count = len(items)
    if count <= limit:
        return list(items)
    indices = sorted({round(i * (count - 1) / (limit - 1)) for i in range(limit)})
    return [items[i] for i in indices]


def _op_from_section(section: dict, values: Mapping[str, float | str]) -> dict:
    """Derive currents from raw operating-point voltages via RC and RE."""
    vb = _real(_values_for(section, "v(base)")[0], "V(base)")
    ve = _real(_values_for(section, "v(emitter)")[0], "V(emitter)")
    vc = _real(_values_for(section, "v(collector)")[0], "V(collector)")
    vcc = float(values["vcc"])
    rc_k = float(values["rc_k"])
    re_k = float(values["re_k"])
    return {
        "vb_v": _r6(vb),
        "ve_v": _r6(ve),
        "vc_v": _r6(vc),
        "vce_v": _r6(vc - ve),
        "ic_ma": _r6((vcc - vc) / rc_k),
        "ie_ma": _r6(ve / re_k),
    }


def _ac_rows(section: dict) -> list[dict]:
    """Compute gain/phase per sweep point from the complex AC raw data."""
    freqs = _values_for(section, "frequency")
    vins = _values_for(section, "v(vin)")
    vouts = _values_for(section, "v(vout)")
    if not freqs or len(freqs) != len(vins) or len(freqs) != len(vouts):
        raise SpiceRunError("ข้อมูล AC จาก ngspice ไม่ครบถ้วน")

    rows: list[dict] = []
    for freq, vin, vout in zip(freqs, vins, vouts):
        freq_hz = _real(freq, "frequency")
        vin_abs = abs(vin)
        vout_abs = abs(vout)
        if vin_abs == 0.0 or not math.isfinite(vin_abs) or not math.isfinite(vout_abs):
            raise SpiceRunError("สัญญาณอินพุต AC จาก ngspice เป็นศูนย์หรือไม่จำกัด")
        rows.append({
            "freq_hz": _r6(freq_hz),
            "gain_db": _r6(20.0 * math.log10(vout_abs / vin_abs)),
            "phase_deg": _r6(
                math.degrees(cmath.phase(vout) - cmath.phase(vin))
            ),
        })
    return rows


def _crossing_frequency(
    lower: dict, upper: dict, threshold: float, rising: bool
) -> float:
    """Linearly interpolate the -3 dB frequency between two adjacent points."""
    g1, g2 = lower["gain_db"], upper["gain_db"]
    f1, f2 = lower["freq_hz"], upper["freq_hz"]
    if g1 == g2:
        return f1
    return f1 + (threshold - g1) * (f2 - f1) / (g2 - g1)


def _summarize_ac(rows: list[dict]) -> dict:
    """Summarize an AC sweep anchored at the 1 kHz reference point."""
    if not rows:
        raise SpiceRunError("ไม่มีข้อมูล AC จาก ngspice")
    ordered = sorted(rows, key=lambda row: row["freq_hz"])
    ref = min(
        range(len(ordered)),
        key=lambda i: abs(ordered[i]["freq_hz"] - AC_REFERENCE_HZ),
    )
    threshold = ordered[ref]["gain_db"] - 3.0

    low = NO_CROSSING
    for i in range(ref, 0, -1):
        before, after = ordered[i - 1], ordered[i]
        if before["gain_db"] <= threshold < after["gain_db"]:
            low = _r6(_crossing_frequency(before, after, threshold, rising=True))
            break

    high = NO_CROSSING
    for i in range(ref + 1, len(ordered)):
        before, after = ordered[i - 1], ordered[i]
        if before["gain_db"] > threshold >= after["gain_db"]:
            high = _r6(_crossing_frequency(before, after, threshold, rising=False))
            break

    return {
        "midband_gain_db": ordered[ref]["gain_db"],
        "phase_1khz_deg": ordered[ref]["phase_deg"],
        "f3db_low_hz": low,
        "f3db_high_hz": high,
    }


def _tran_from_section(section: dict, values: Mapping[str, float | str]) -> dict:
    """Convert transient seconds to ms and classify input/output polarity."""
    times_raw = _values_for(section, "time")
    vins_raw = _values_for(section, "v(vin)")
    vouts_raw = _values_for(section, "v(vout)")
    if not times_raw or len(times_raw) != len(vins_raw) or len(times_raw) != len(vouts_raw):
        raise SpiceRunError("ข้อมูล Transient จาก ngspice ไม่ครบถ้วน")

    times = [_real(value, "time") * 1000.0 for value in times_raw]
    vins = [_real(value, "v(vin)") for value in vins_raw]
    vouts = [_real(value, "v(vout)") for value in vouts_raw]

    mean_in = sum(vins) / len(vins)
    mean_out = sum(vouts) / len(vouts)
    covariance = sum(
        (vin - mean_in) * (vout - mean_out) for vin, vout in zip(vins, vouts)
    )
    phase = "inverted" if covariance < 0.0 else "non-inverted"
    indices = _downsample(list(range(len(times))), MAX_TRAN_POINTS)

    return {
        "time_ms": [_r6(times[i]) for i in indices],
        "vin_v": [_r6(vins[i]) for i in indices],
        "vout_v": [_r6(vouts[i]) for i in indices],
        "points": len(times),
        "phase": phase,
        "vin_pp_v": _r6(max(vins) - min(vins)),
        "vout_pp_v": _r6(max(vouts) - min(vouts)),
    }


def _build_warnings(
    op: dict,
    analysis: str,
    values: Mapping[str, float | str],
    ac_rows: list[dict] | None = None,
) -> list[str]:
    warnings: list[str] = []
    if op["ic_ma"] <= 0.01:
        warnings.append("IC ใกล้ศูนย์: ตรวจสอบว่าทรานซิสเตอร์อยู่ในโซน Cutoff หรือไม่")
    if op["vce_v"] < 0.20:
        warnings.append("VCE ต่ำกว่า 0.20 V: อาจอยู่ในโซน Saturation ผลการจำลองอาจไม่เป็นเชิงเส้น")
    if analysis == "ac" and ac_rows:
        closest = min((row["freq_hz"] for row in ac_rows),
                      key=lambda f: abs(f - AC_REFERENCE_HZ))
        if closest != AC_REFERENCE_HZ:
            warnings.append("ไม่มีจุดความถี่ 1 kHz พอดีในข้อมูล AC ใช้จุดใกล้เคียงในการสรุปผล")
    if analysis == "transient" and float(values["freq_khz"]) < 0.2:
        warnings.append("ความถี่ต่ำเกินไปสำหรับหน้าต่าง Transient 5 ms อาจเห็นไม่ครบหนึ่งรอบ")
    return warnings


def run_simulation(
    values: dict,
    *,
    ngspice_path: str | None = None,
    workdir: str | None = None,
) -> dict:
    """Run one ngspice analysis and return parsed, display-ready results.

    ``workdir`` is an optional parent directory for a fresh temporary run
    directory; the directory is always removed when the run finishes.
    """
    checked = _validate_values(values)
    engine = ngspice_path or find_ngspice()
    if not engine:
        raise SpiceRunError(ENGINE_MISSING_MESSAGE)

    netlist = _build_netlist(checked)
    parent = Path(workdir).expanduser() if workdir else None
    if parent is not None:
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SpiceRunError(f"ไม่สามารถสร้างโฟลเดอร์ทำงานชั่วคราวได้: {exc}") from exc

    try:
        with tempfile.TemporaryDirectory(prefix="spice_lab4_", dir=parent) as tmp:
            tmp_path = Path(tmp)
            cir_path = tmp_path / "circuit.cir"
            log_path = tmp_path / "run.log"
            raw_path = tmp_path / "run.raw"
            cir_path.write_text(netlist, encoding="ascii")

            command = [
                str(engine), "-b",
                "-o", str(log_path),
                "-r", str(raw_path),
                str(cir_path),
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=str(tmp_path),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=TIMEOUT_S,
                )
            except subprocess.TimeoutExpired as exc:
                raise SpiceRunError(
                    f"ngspice ใช้เวลาเกิน {TIMEOUT_S} วินาที จึงยุติการจำลอง"
                ) from exc
            except FileNotFoundError as exc:
                raise SpiceRunError(
                    f"ไม่พบโปรแกรม ngspice ที่ตำแหน่ง {engine}"
                ) from exc
            except OSError as exc:
                raise SpiceRunError(f"ไม่สามารถรัน ngspice ได้: {exc}") from exc

            log_text = log_path.read_text(encoding="utf-8", errors="replace") \
                if log_path.is_file() else ""
            log_excerpt = log_text[-LOG_CHARS:]

            if completed.returncode != 0:
                detail = log_excerpt or str(completed.stderr or "")
                raise SpiceRunError(
                    f"ngspice หยุดทำงานด้วยรหัส {completed.returncode}: {detail}"
                )
            if not raw_path.is_file() or raw_path.stat().st_size == 0:
                raise SpiceRunError("ngspice ไม่ได้สร้างไฟล์ข้อมูลผลลัพธ์ (raw file)")

            raw_text = raw_path.read_text(encoding="utf-8", errors="replace")
            version = _extract_version(raw_text, completed.stdout, log_text)
            sections = _parse_raw_text(raw_text)

            op_section = _section_by_plotname(sections, _PLOT_OP)
            op = _op_from_section(op_section, checked)

            ac: list[dict] = []
            ac_summary: dict = {}
            tran: dict = {}
            ac_rows: list[dict] = []
            if checked["analysis"] == "ac":
                ac_rows = _ac_rows(_section_by_plotname(sections, _PLOT_AC))
                ac_summary = _summarize_ac(ac_rows)
                ac = _downsample(ac_rows, MAX_AC_POINTS)
            elif checked["analysis"] == "transient":
                tran = _tran_from_section(
                    _section_by_plotname(sections, _PLOT_TRAN), checked
                )

            return {
                "analysis": checked["analysis"],
                "status": "success",
                "engine": "ngspice",
                "version": version,
                "model": MODEL,
                "netlist": netlist,
                "log_excerpt": log_excerpt,
                "op": op,
                "ac": ac,
                "ac_summary": ac_summary,
                "tran": tran,
                "warnings": _build_warnings(
                    op, str(checked["analysis"]), checked, ac_rows
                ),
            }
    except (OSError, UnicodeError) as exc:
        raise SpiceRunError(f"ไม่สามารถอ่านหรือเขียนไฟล์สำหรับ ngspice ได้: {exc}") from exc


__all__ = [
    "ANALYSES",
    "SIM_DEFAULTS",
    "SimInputError",
    "SpiceRunError",
    "parse_sim_inputs",
    "run_simulation",
    "find_ngspice",
]
