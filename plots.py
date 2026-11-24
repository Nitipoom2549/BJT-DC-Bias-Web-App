"""Server-side SVG plots for the Lab 4 ngspice simulator.

The functions in this module only map numbers supplied by ``spice_engine`` to
SVG coordinates.  They do not run a simulator, do not solve circuits, and do
not ship JavaScript to the browser.  Empty or unusable input produces a plot
with a Thai "no data" message instead of a drawn (fabricated) trace.
"""

from __future__ import annotations

import html
import math
from collections.abc import Iterable, Sequence
from typing import Any

NO_DATA_MESSAGE = "ไม่มีข้อมูลจากการรันจริง"

_COLOR_AXIS = "#17344b"
_COLOR_TEXT = "#234a63"
_COLOR_MUTED = "#546d83"
_COLOR_GRID = "#dbe6ef"
_COLOR_GAIN = "#1d638b"
_COLOR_PHASE = "#b85c2c"
_COLOR_VIN = "#1d638b"
_COLOR_VOUT = "#b85c2c"
_COLOR_REF = "#0c8078"

_FONT = "Tahoma, sans-serif"


# --------------------------------------------------------------------------- #
# Small helpers: escaping, number cleaning and SVG primitives
# --------------------------------------------------------------------------- #

def _esc(value: Any) -> str:
    """Escape every text fragment before it is written into XML."""
    return html.escape(str(value), quote=True)


def _size(value: Any, default: int) -> int:
    number = _finite(value)
    if number is None or number <= 0:
        return default
    return max(120, int(number))


def _finite(value: Any) -> float | None:
    """Return a finite float, or None for missing/non-numeric values."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _num(value: float) -> str:
    """Compact, deterministic number text for axis labels."""
    if value == 0:
        return "0"
    magnitude = abs(value)
    if magnitude >= 100_000 or magnitude < 0.001:
        return f"{value:.2e}"
    return f"{value:g}"


def _label(value: float, unit: str) -> str:
    return f"{_num(value)} {unit}" if unit else _num(value)


def _frequency_label(hz: float) -> str:
    if hz >= 1_000_000:
        return _label(hz / 1_000_000, "MHz")
    if hz >= 1_000:
        return _label(hz / 1_000, "kHz")
    return _label(hz, "Hz")


def _time_label(ms: float) -> str:
    return _label(ms, "ms")


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def _linear_ticks(low: float, high: float, count: int = 5) -> list[float]:
    """Human-friendly linear tick values inside ``[low, high]``."""
    if not math.isfinite(low) or not math.isfinite(high) or high <= low:
        return [low if math.isfinite(low) else 0.0]
    raw = (high - low) / max(1, count - 1)
    magnitude = 10.0 ** math.floor(math.log10(raw))
    normalised = raw / magnitude
    if normalised < 1.5:
        step = magnitude
    elif normalised < 3:
        step = 2 * magnitude
    elif normalised < 7:
        step = 5 * magnitude
    else:
        step = 10 * magnitude
    first = math.ceil(low / step - 1e-9) * step
    ticks: list[float] = []
    value = first
    while value <= high + step * 1e-9 and len(ticks) < count + 2:
        ticks.append(0.0 if abs(value) < step * 1e-9 else value)
        value += step
    if len(ticks) < 2:
        return [low, high]
    return ticks


def _log_ticks(low: float, high: float, count: int = 6) -> list[float]:
    """Decade ticks for a logarithmic frequency axis."""
    if low <= 0 or high <= low:
        return [low]
    first_exp = math.floor(math.log10(low))
    last_exp = math.ceil(math.log10(high))
    step_exp = max(1, math.ceil((last_exp - first_exp + 1) / max(1, count)))
    ticks = [
        10.0 ** exponent
        for exponent in range(first_exp, last_exp + 1, step_exp)
        if low <= 10.0 ** exponent <= high
    ]
    if len(ticks) < 2:
        return [low, high]
    return ticks


def _svg_start(width: int, height: int, title: str, description: str) -> list[str]:
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'role="img" preserveAspectRatio="xMidYMid meet" '
        f'aria-label="{_esc(title)}">',
        f"<title>{_esc(title)}</title>",
        f"<desc>{_esc(description)}</desc>",
    ]


def _no_data_svg(width: int, height: int, title: str) -> str:
    parts = _svg_start(width, height, title, NO_DATA_MESSAGE)
    parts.extend(
        [
            f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="8" '
            f'fill="#f8fbfe" stroke="{_COLOR_GRID}"/>',
            f'<text x="{width / 2:.1f}" y="{height / 2 - 4:.1f}" text-anchor="middle" '
            f'font-family="{_FONT}" font-size="18" font-weight="700" '
            f'fill="{_COLOR_TEXT}">{_esc(NO_DATA_MESSAGE)}</text>',
            f'<text x="{width / 2:.1f}" y="{height / 2 + 22:.1f}" text-anchor="middle" '
            f'font-family="{_FONT}" font-size="12" fill="{_COLOR_MUTED}">'
            f"{_esc(title)}</text>",
            "</svg>",
        ]
    )
    return "\n".join(parts) + "\n"


def _grid_line(x1: float, y1: float, x2: float, y2: float, dashed: bool = False) -> str:
    dash = ' stroke-dasharray="4 4"' if dashed else ""
    return (
        f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
        f'stroke="{_COLOR_GRID}" stroke-width="1"{dash}/>'
    )


def _axis_line(x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
        f'stroke="{_COLOR_AXIS}" stroke-width="1.5"/>'
    )


def _text(
    x: float,
    y: float,
    value: Any,
    *,
    anchor: str = "start",
    size: int = 12,
    color: str = _COLOR_TEXT,
    weight: str = "400",
) -> str:
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" '
        f'font-family="{_FONT}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}">{_esc(value)}</text>'
    )


def _legend_item(x: float, y: float, label: str, color: str) -> list[str]:
    return [
        f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{x + 22:.2f}" y2="{y:.2f}" '
        f'stroke="{color}" stroke-width="3" stroke-linecap="round"/>',
        _text(x + 29, y + 4, label, color=_COLOR_TEXT, size=12, weight="700"),
    ]


def _polyline(
    coordinates: Sequence[tuple[float, float]], color: str, label: str
) -> list[str]:
    """Draw one trace from already-validated (x, y) pairs only."""
    if not coordinates:
        return []
    points = " ".join(f"{x:.2f},{y:.2f}" for x, y in coordinates)
    parts = [
        f'<polyline points="{points}" fill="none" stroke="{color}" '
        'stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">'
        f"<title>{_esc(label)}</title></polyline>"
    ]
    if len(coordinates) == 1:
        x, y = coordinates[0]
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" fill="{color}"/>')
    return parts


def _series_from_points(points: Iterable[Any], key: str) -> list[float]:
    values: list[float] = []
    for point in points:
        if not isinstance(point, dict):
            continue
        number = _finite(point.get(key))
        if number is not None:
            values.append(number)
    return values


# --------------------------------------------------------------------------- #
# AC frequency response
# --------------------------------------------------------------------------- #

def ac_plot_svg(points: list[dict], width: int = 720, height: int = 300) -> str:
    """Render gain (dB, left axis) and phase (°, right axis) versus frequency.

    ``points`` items are expected to contain ``freq_hz``, ``gain_db`` and
    ``phase_deg``.  Non-positive/non-numeric frequencies and missing trace
    values are skipped; no line is invented for them.
    """
    w, h = _size(width, 720), _size(height, 300)
    title = "AC frequency response — Gain (dB) and Phase (°)"
    source = list(points) if isinstance(points, (list, tuple)) else []
    usable = [point for point in source if isinstance(point, dict)]

    frequencies: list[float] = []
    for point in usable:
        frequency = _finite(point.get("freq_hz"))
        if frequency is not None and frequency > 0:
            frequencies.append(frequency)
    if not frequencies:
        return _no_data_svg(w, h, title)

    gains = _series_from_points(usable, "gain_db")
    phases = _series_from_points(usable, "phase_deg")

    x_min, x_max = min(frequencies), max(frequencies)
    if x_max <= x_min:  # one frequency only: widen the axis, not the data
        x_min, x_max = x_min / 10.0, x_max * 10.0
    log_min, log_max = math.log10(x_min), math.log10(x_max)

    def x_of(frequency: float) -> float:
        return left + (math.log10(frequency) - log_min) / (log_max - log_min) * plot_w

    # Y domains come only from the supplied numbers.  Fallbacks keep the axes
    # readable when a trace is absent; they never create a fake trace.
    g_low, g_high = (min(gains), max(gains)) if gains else (-1.0, 1.0)
    g_pad = max(0.2, (g_high - g_low) * 0.08)
    g_min, g_max = g_low - g_pad, g_high + g_pad
    p_low, p_high = (min(phases), max(phases)) if phases else (-1.0, 1.0)
    p_centre = (p_low + p_high) / 2.0
    p_half = max(5.0, (p_high - p_low) * 0.60)
    p_min, p_max = p_centre - p_half, p_centre + p_half

    left, right, top, bottom = 64, 64, 52, 52
    plot_w = w - left - right
    plot_h = h - top - bottom
    plot_bottom = h - bottom
    if plot_w <= 10 or plot_h <= 10:
        return _no_data_svg(w, h, title)

    def gain_y(value: float) -> float:
        return top + (g_max - value) / (g_max - g_min) * plot_h

    def phase_y(value: float) -> float:
        return top + (p_max - value) / (p_max - p_min) * plot_h

    parts = _svg_start(
        w,
        h,
        title,
        "ความถี่ในหน่วย Hz แกนซ้ายเป็น gain dB แกนขวาเป็น phase องศา ข้อมูลจาก ngspice",
    )

    # Legend and axis headings.
    parts.append(_text(left, 18, "Gain (dB)", color=_COLOR_GAIN, size=13, weight="700"))
    parts.append(
        _text(
            w - right,
            18,
            "Phase (°)",
            anchor="end",
            color=_COLOR_PHASE,
            size=13,
            weight="700",
        )
    )
    parts.extend(_legend_item(left + 150, 15, "Gain (dB)", _COLOR_GAIN))
    parts.extend(_legend_item(left + 300, 15, "Phase (°)", _COLOR_PHASE))

    # Gridlines and tick labels: gain on the left, phase on the right.
    for tick in _linear_ticks(g_min, g_max, 5):
        if not (g_min <= tick <= g_max):
            continue
        y = gain_y(tick)
        parts.append(_grid_line(left, y, w - right, y))
        parts.append(
            _text(left - 8, y + 4, _label(tick, "dB"), anchor="end",
                  color=_COLOR_MUTED, size=11)
        )
        phase_tick = p_max - (y - top) / plot_h * (p_max - p_min)
        parts.append(
            _text(w - right + 8, y + 4, _label(phase_tick, "°"),
                  color=_COLOR_MUTED, size=11)
        )

    x_ticks = _log_ticks(x_min, x_max, 6)
    for tick in x_ticks:
        x = x_of(tick)
        parts.append(_grid_line(x, top, x, plot_bottom))
        parts.append(
            _text(x, plot_bottom + 18, _frequency_label(tick), anchor="middle",
                  color=_COLOR_MUTED, size=11)
        )

    # -3 dB reference: useful when gains were supplied.  The reference is the
    # highest supplied gain minus 3 dB (a display guide, not a simulation).
    if gains:
        reference = max(gains) - 3.0
        absolute = -3.0
        lines: list[float] = []
        if g_min <= reference <= g_max:
            lines.append(reference)
        if g_min <= absolute <= g_max and abs(absolute - reference) > 0.05:
            lines.append(absolute)
        for value in lines:
            y = gain_y(value)
            parts.append(
                f'<line x1="{left:.2f}" y1="{y:.2f}" x2="{w - right:.2f}" y2="{y:.2f}" '
                f'stroke="{_COLOR_REF}" stroke-width="1.5" stroke-dasharray="7 4"/>'
            )
            parts.append(
                _text(left + 6, y - 6, "-3 dB", color=_COLOR_REF, size=11, weight="700")
            )

    # Axes are drawn after the grid so they stay visible.
    parts.extend(
        [
            _axis_line(left, top, left, plot_bottom),
            _axis_line(left, plot_bottom, w - right, plot_bottom),
            _axis_line(w - right, top, w - right, plot_bottom),
            _text((left + w - right) / 2, h - 8, "Frequency (Hz)",
                  anchor="middle", size=12, weight="700"),
            _text(left, top - 12, "Gain (dB)", color=_COLOR_GAIN, size=11, weight="700"),
            _text(w - right, top - 12, "Phase (°)", anchor="end",
                  color=_COLOR_PHASE, size=11, weight="700"),
        ]
    )

    # Traces: each point is used only when its own value is present.
    gain_coords: list[tuple[float, float]] = []
    phase_coords: list[tuple[float, float]] = []
    for point in usable:
        frequency = _finite(point.get("freq_hz"))
        if frequency is None or frequency <= 0:
            continue
        gain = _finite(point.get("gain_db"))
        phase = _finite(point.get("phase_deg"))
        x = _clamp(x_of(frequency), left, w - right)
        if gain is not None:
            gain_coords.append((x, _clamp(gain_y(gain), top, plot_bottom)))
        if phase is not None:
            phase_coords.append((x, _clamp(phase_y(phase), top, plot_bottom)))

    parts.extend(_polyline(gain_coords, _COLOR_GAIN, "Gain (dB)"))
    parts.extend(_polyline(phase_coords, _COLOR_PHASE, "Phase (°)"))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# --------------------------------------------------------------------------- #
# Transient response
# --------------------------------------------------------------------------- #

def tran_plot_svg(tran: dict, width: int = 720, height: int = 320) -> str:
    """Render Vin and Vout versus time (ms) from ``.tran`` result arrays."""
    w, h = _size(width, 720), _size(height, 320)
    title = "Transient response — Vin (V) and Vout (V)"
    data = tran if isinstance(tran, dict) else {}

    def as_list(key: str) -> list[Any]:
        value = data.get(key)
        return list(value) if isinstance(value, (list, tuple)) else []

    times_raw = as_list("time_ms")
    vin_raw = as_list("vin_v")
    vout_raw = as_list("vout_v")

    def pairs(values: Sequence[Any]) -> list[tuple[float, float]]:
        result: list[tuple[float, float]] = []
        for index, value in enumerate(values):
            if index >= len(times_raw):
                break
            time = _finite(times_raw[index])
            voltage = _finite(value)
            if time is not None and voltage is not None:
                result.append((time, voltage))
        return result

    vin_points = pairs(vin_raw)
    vout_points = pairs(vout_raw)
    if not vin_points and not vout_points:
        return _no_data_svg(w, h, title)

    all_times = [t for t, _ in vin_points + vout_points]
    all_voltages = [v for _, v in vin_points + vout_points]
    t_min, t_max = min(all_times), max(all_times)
    if t_max <= t_min:
        t_min, t_max = t_min - 0.5, t_max + 0.5
    v_low, v_high = min(all_voltages), max(all_voltages)
    v_span = v_high - v_low
    v_pad = max(abs(v_high) * 0.05, v_span * 0.08, 0.001)
    v_min, v_max = v_low - v_pad, v_high + v_pad

    left, right, top, bottom = 64, 24, 52, 52
    plot_w = w - left - right
    plot_h = h - top - bottom
    plot_bottom = h - bottom
    if plot_w <= 10 or plot_h <= 10:
        return _no_data_svg(w, h, title)

    def x_of(time: float) -> float:
        return left + (time - t_min) / (t_max - t_min) * plot_w

    def y_of(voltage: float) -> float:
        return top + (v_max - voltage) / (v_max - v_min) * plot_h

    parts = _svg_start(
        w,
        h,
        title,
        "เวลาในหน่วย ms แกนแรงดันเป็นโวลต์ สัญญาณ Vin และ Vout จาก ngspice .tran",
    )
    parts.append(_text(left, 18, "Voltage (V)", color=_COLOR_TEXT, size=13, weight="700"))
    legend_x = left + 150
    if vin_points:
        parts.extend(_legend_item(legend_x, 15, "Vin (V)", _COLOR_VIN))
        legend_x += 130
    if vout_points:
        parts.extend(_legend_item(legend_x, 15, "Vout (V)", _COLOR_VOUT))

    for tick in _linear_ticks(v_min, v_max, 5):
        if not (v_min <= tick <= v_max):
            continue
        y = y_of(tick)
        parts.append(_grid_line(left, y, w - right, y))
        parts.append(
            _text(left - 8, y + 4, _label(tick, "V"), anchor="end",
                  color=_COLOR_MUTED, size=11)
        )

    for tick in _linear_ticks(t_min, t_max, 5):
        if not (t_min <= tick <= t_max):
            continue
        x = x_of(tick)
        parts.append(_grid_line(x, top, x, plot_bottom))
        parts.append(
            _text(x, plot_bottom + 18, _time_label(tick), anchor="middle",
                  color=_COLOR_MUTED, size=11)
        )

    parts.extend(
        [
            _axis_line(left, top, left, plot_bottom),
            _axis_line(left, plot_bottom, w - right, plot_bottom),
            _text((left + w - right) / 2, h - 8, "Time (ms)",
                  anchor="middle", size=12, weight="700"),
            _text(left, top - 12, "Voltage (V)", size=11, weight="700"),
        ]
    )

    if vin_points:
        coords = [
            (_clamp(x_of(t), left, w - right), _clamp(y_of(v), top, plot_bottom))
            for t, v in vin_points
        ]
        parts.extend(_polyline(coords, _COLOR_VIN, "Vin (V)"))
    if vout_points:
        coords = [
            (_clamp(x_of(t), left, w - right), _clamp(y_of(v), top, plot_bottom))
            for t, v in vout_points
        ]
        parts.extend(_polyline(coords, _COLOR_VOUT, "Vout (V)"))

    if not vin_points or not vout_points:
        missing = []
        if not vin_points:
            missing.append("Vin")
        if not vout_points:
            missing.append("Vout")
        parts.append(
            _text(left + 8, plot_bottom - 8, f"ไม่มีข้อมูล {', '.join(missing)}",
                  color=_COLOR_MUTED, size=11)
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"
