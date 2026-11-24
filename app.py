"""Flask routes: Lab 3 analytical DC bias + Lab 4 ngspice CE simulator."""

from __future__ import annotations

from flask import Flask, render_template, request

from dc_bias import (
    BIAS_MODES,
    INVALID_MODE_MESSAGE,
    MODE_DEFAULTS,
    OUTPUT_UNITS,
    REGION_LABELS,
    BiasInputError,
    parse_inputs,
    solve_bias,
)
from plots import ac_plot_svg, tran_plot_svg
from spice_engine import (
    ANALYSES,
    SIM_DEFAULTS,
    SimInputError,
    SpiceRunError,
    parse_sim_inputs,
    run_simulation,
)

MODE_LABELS = {
    "divider": "Voltage-Divider Bias",
    "fixed": "Fixed Bias (RB ตัวเดียว)",
    "emitter": "Emitter Bias (RB + RE)",
}

# ลำดับการแสดงผลในตารางรายละเอียด (คีย์ผลลัพธ์, ป้ายกำกับ)
DISPLAY_ROWS = (
    ("vth_v", "VTH"),
    ("rth_kohm", "RTH"),
    ("ib_ua", "IB"),
    ("ic_ma", "IC"),
    ("ie_ma", "IE"),
    ("ve_v", "VE"),
    ("vb_v", "VB"),
    ("vc_v", "VC"),
    ("vce_v", "VCE"),
    ("power_q_mw", "กำลังสูญเสียที่ Q"),
)

TILE_KEYS = (
    ("vb_v", "VB"),
    ("ve_v", "VE"),
    ("vc_v", "VC"),
    ("vce_v", "VCE"),
    ("ic_ma", "IC"),
)


def analytical_reference(values: dict) -> dict | None:
    """Lab 3 reference for the same divider circuit (fixed β and VBE)."""
    form = {
        "vcc": str(values["vcc"]),
        "r1": str(values["r1_k"]),
        "r2": str(values["r2_k"]),
        "rc": str(values["rc_k"]),
        "re": str(values["re_k"]),
        "beta": "200",
        "vbe": "0.70",
        "r_unit": "kohm",
    }
    try:
        parsed = parse_inputs(form, "divider")
        result = solve_bias("divider", parsed)
    except (BiasInputError, ValueError, KeyError):
        return None
    out = {key: result["values"].get(key) for key, _ in TILE_KEYS}
    out["ie_ma"] = result["values"].get("ie_ma")
    out["assumptions"] = result.get("assumptions", [])
    return out


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    if test_config:
        app.config.update(test_config)

    @app.template_filter("num3")
    def num3(value: float) -> str:
        return f"{value:,.3f}"

    def render_page(
        form,
        mode: str = "divider",
        result: dict | None = None,
        errors: dict[str, str] | None = None,
        status: int = 200,
    ):
        rows = []
        tiles = []
        region_label = ""
        if result:
            values = result["values"]
            rows = [
                {"label": label, "value": values[key], "unit": OUTPUT_UNITS[key]}
                for key, label in DISPLAY_ROWS
                if key in values
            ]
            tiles = [
                {"label": label, "value": values[key], "unit": OUTPUT_UNITS[key]}
                for key, label in TILE_KEYS
                if key in values
            ]
            region_label = REGION_LABELS.get(result["region"], result["region"])

        return (
            render_template(
                "index.html",
                form=form,
                mode=mode,
                mode_labels=MODE_LABELS,
                result=result,
                rows=rows,
                tiles=tiles,
                region_label=region_label,
                errors=errors or {},
            ),
            status,
        )

    def render_spice_page(
        form=None,
        errors: dict | None = None,
        error: str | None = None,
        result: dict | None = None,
        ac_svg: str = "",
        tran_svg: str = "",
        analytical: dict | None = None,
        status: int = 200,
    ):
        return (
            render_template(
                "spice.html",
                form=form or SIM_DEFAULTS,
                errors=errors or {},
                error=error,
                result=result,
                ac_svg=ac_svg,
                tran_svg=tran_svg,
                analytical=analytical,
                sim_defaults=SIM_DEFAULTS,
                analyses=ANALYSES,
            ),
            status,
        )

    @app.get("/")
    def index():
        if request.args.get("view") == "spice":
            return render_spice_page()
        mode = request.args.get("mode", "divider")
        if mode not in BIAS_MODES:
            return render_page(
                MODE_DEFAULTS["divider"],
                "divider",
                errors={"mode": INVALID_MODE_MESSAGE},
                status=400,
            )
        return render_page(MODE_DEFAULTS[mode], mode)

    @app.post("/calculate")
    @app.post("/")
    def calculate():
        submitted = request.form
        mode = submitted.get("mode", "divider")
        if mode not in BIAS_MODES:
            return render_page(
                MODE_DEFAULTS["divider"],
                "divider",
                errors={"mode": INVALID_MODE_MESSAGE},
                status=400,
            )
        try:
            values = parse_inputs(submitted, mode)
            result = solve_bias(mode, values)
        except BiasInputError as exc:
            return render_page(submitted, mode, errors=exc.errors, status=400)
        return render_page(submitted, mode, result=result)

    @app.post("/simulate")
    def simulate():
        submitted = request.form
        try:
            values = parse_sim_inputs(submitted)
        except SimInputError as exc:
            return render_spice_page(
                form=submitted,
                errors=exc.errors,
                error="ตรวจสอบข้อมูลนำเข้าก่อนรัน ngspice",
                status=400,
            )

        try:
            result = run_simulation(values)
        except SpiceRunError as exc:
            return render_spice_page(form=submitted, error=str(exc), status=503)

        ac_svg = ac_plot_svg(result["ac"]) if result.get("ac") else ""
        tran_svg = tran_plot_svg(result["tran"]) if result.get("tran") else ""
        analytical = analytical_reference(values) if values["analysis"] == "dc" else None
        return render_spice_page(
            form=submitted,
            result=result,
            ac_svg=ac_svg,
            tran_svg=tran_svg,
            analytical=analytical,
        )

    return app


app = create_app()
