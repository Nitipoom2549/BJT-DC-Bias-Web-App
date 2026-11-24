# BJT DC Bias + CE Amplifier Simulator Web App

Lab 02–04 · ENG29 2121 · 2/2569

A small Flask + Python application that (1) calculates the DC operating point
of an NPN Common-Emitter amplifier with the Lab 3 analytical model and
(2) simulates one CE voltage-divider amplifier with **real ngspice** (`.op`,
`.ac`, `.tran`). All physics runs server-side; the browser only sends values
and displays validated results with units and provenance.

## Scope

Included:

- NPN Common-Emitter DC bias in three selectable analytical modes: Voltage
  Divider, Fixed, and Emitter (single supply).
- Inputs (all modes): `VCC`, `RC`, `β`, `VBE`. Per mode: `R1`/`R2`/`RE`
  (divider), `RB` (fixed), `RB`/`RE` (emitter).
- Outputs: `VB`, `VE`, `VC`, `VCE`, `IC`, plus `IE`, `IB`, and `VTH`/`RTH`
  for the divider.
- Input validation with readable Thai errors, per mode.
- Cutoff and saturation warnings (divider); model-limit warnings for the new
  modes.
- Unit handling: resistances in Ω or kΩ.
- Lab 04: CE voltage-divider SPICE simulation (DC operating point, AC Bode,
  transient waveform) generated from a fresh netlist per submission. Real
  ngspice log/raw output, engine version, model, run status, and error paths
  are surfaced in the UI. Analytical Lab 3 values are shown separately and
  clearly labelled so the two models are never mixed.

Not included: other bias types, FETs, interactive schematic editing, or
client-side physics.

## Bias modes

| Mode | Extra inputs | Equations |
|---|---|---|
| `divider` | `R1`, `R2`, `RE` | `VTH = VCC·R2/(R1+R2)`, `RTH = R1·R2/(R1+R2)`, `IB = (VTH−VBE)/(RTH+(β+1)RE)` |
| `fixed` | `RB` | `IB = (VCC−VBE)/RB`, `VE = 0`, `VB = VBE`, `VCE = VC` |
| `emitter` | `RB`, `RE` | `IB = (VCC−VBE)/(RB+(β+1)RE)` |

Shared by all three:

```text
IC  = β × IB
IE  = (β + 1) × IB
VE  = IE × RE        (0 V for Fixed)
VB  = VE + VBE
VC  = VCC − IC × RC
VCE = VC − VE
```

Every solver returns the same dict shape, with unit-suffixed keys:

```text
{"mode": ..., "region": ..., "warnings": [...], "assumptions": [...],
 "values": {"vth_v": ..., "rth_kohm": ..., "ib_ua": ..., "ic_ma": ...,
            "ie_ma": ..., "ve_v": ..., "vb_v": ..., "vc_v": ...,
            "vce_v": ..., "power_q_mw": ...}}
```

`divider` keeps its Lab 2 cutoff/saturation solution. The two new modes follow
the Lab 3 handout: when `IB ≤ 0` or `VCE ≤ 0.20 V`, the page shows the computed
values with a warning that the forward-active model may not apply; it does not
solve a cutoff/saturation operating point.

## Project structure

```text
.
├── app.py                 # Flask app factory, routes, template filters
├── dc_bias.py             # pure engineering: Lab 3 DC parsing/solvers
├── spice_engine.py        # Lab 4: netlist build, ngspice batch run, raw parse
├── plots.py               # pure server-side SVG from simulation data
├── templates/index.html   # Lab 3 server-rendered page with mode selector
├── templates/spice.html   # Lab 4 simulator form, status, results, charts
├── static/style.css       # responsive presentation
├── tests/
│   ├── test_dc_bias.py    # engineering and validation tests
│   ├── test_web.py        # Flask test-client tests
│   └── test_spice_engine.py # netlist/parse/validation/error tests
├── docs/
│   ├── design-note.md     # architecture and decisions
│   ├── validation.md      # independent hand calculation + test map
│   ├── reflection.md      # answers to the handout questions
│   └── superpowers/       # design spec and implementation plans
├── requirements.txt
└── .gitignore
```

`dc_bias.py` must stay free of Flask, HTML, and HTTP imports. `app.py` owns
transport and rendering only. `dc_bias.solve_bias(mode, values)` dispatches to
`solve_voltage_divider_bias`, `solve_fixed_bias`, or `solve_emitter_bias`.

## Requirements

- Python 3.11 or newer (developed with Python 3.14.2).
- Flask 3.x.
- ngspice 4.x on `PATH` for Lab 04. Verified with **ngspice 47** (64-bit
  Windows build, `ngspice-47 ... Build Aug 11 2026`). The BJT model in the
  generated netlist is `QNPN NPN(IS=1E-14 BF=200 BR=0.1 VAF=100)`.
- No JavaScript framework, database, or external web service.

On Windows the Python launcher is often `py` rather than `python`. Substitute
accordingly.

### Install ngspice (Windows)

1. Download the 64-bit Windows archive from the ngspice SourceForge project
   (`ng-spice-rework/47/ngspice-47_64.7z`). If the default mirror returns a
   challenge page, try a `*.dl.sourceforge.net` mirror.
2. Extract with 7-Zip to `%LOCALAPPDATA%\Programs` so the binary is at
   `%LOCALAPPDATA%\Programs\Spice64\bin\ngspice_con.exe`.
3. Add that `bin` folder to the user `PATH` (or set `NGSPICE_PATH` to the
   executable). The engine also searches common install folders.
4. Verify:

```powershell
& "$env:LOCALAPPDATA\Programs\Spice64\bin\ngspice_con.exe" --version
```

The app never fabricates results: if ngspice is missing, times out, or emits
an error, `/simulate` shows an error status instead of a stale chart.

## Setup

Clone the repository, then create the virtual environment:

```powershell
git clone <repository-url>
cd "BJT DC Bias Web App"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Linux/macOS:

```bash
git clone <repository-url>
cd "BJT DC Bias Web App"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run

Windows:

```powershell
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Linux/macOS:

```bash
python -m flask --app app run --debug
```

Open <http://127.0.0.1:5000/> for the Lab 3 analytical DC bias calculator, or
<http://127.0.0.1:5000/?view=spice> for the Lab 4 CE amplifier simulator. The
server binds to localhost only. The simulator posts to `/simulate`; each run
creates a fresh temporary netlist, invokes ngspice in batch mode, parses the raw
output, and renders status/results from that run. No result survives a failed
run.

## Test

Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux/macOS:

```bash
python -m unittest discover -s tests -v
```

Expected: all tests pass, 0 failures, 0 errors. Lab 4 engine unit tests use
a handcrafted raw sample and do not require ngspice to be installed; a real
smoke run is recorded in [`docs/validation.md`](docs/validation.md).

## Lab 04 simulator inputs

The CE reference circuit uses `VCC = 12 V`, `R1 = 100 kΩ`, `R2 = 22 kΩ`,
`RC = 2.2 kΩ`, `RE = 1 kΩ`, `RL = 10 kΩ`, `Cin = Cout = 10 µF`, and a
`10 mV peak`, `1 kHz` source unless changed in the form. Resistances are entered
in kΩ, capacitors in µF, amplitude in mV peak, and frequency in kHz. Analysis
choice: `dc` (`.op`), `ac` (`.ac dec 20 10 10Meg`), or `transient`
(`.tran 1u 5m 0`). The generated netlist and log excerpt are available in the
page's expandable provenance panel.

Analytical Lab 3 DC values (`β = 200`, `VBE = 0.70 V`) appear in a separate
table when DC is run. They need not equal SPICE: Lab 3 uses fixed β/VBE and no
Early effect, while ngspice uses the Gummel-Poon BJT model above. Differences
are reported, not hidden. If an AC sweep has no −3 dB crossing, the UI says
"not determined in sweep range" instead of inventing a value.

## Reference case (Lab 3 analytical)

`VCC = 12 V`, `R1 = 100 kΩ`, `R2 = 22 kΩ`, `RC = 2.2 kΩ`, `RE = 1 kΩ`,
`β = 100`, `VBE = 0.70 V`.

| Quantity | Value |
|---|---|
| VTH | 2.163934 V |
| RTH | 18.032787 kΩ |
| IB | 12.298581 µA |
| IC | 1.229858 mA |
| IE | 1.242157 mA |
| VE | 1.242157 V |
| VB | 1.942157 V |
| VC | 9.294312 V |
| VCE | 8.052155 V |

These values are derived independently by hand in
[`docs/validation.md`](docs/validation.md) and asserted by the tests.

## Model

```text
VTH = VCC × R2 / (R1 + R2)
RTH = R1 × R2 / (R1 + R2)
IB  = (VTH − VBE) / (RTH + (β + 1) × RE)
IC  = β × IB
IE  = (β + 1) × IB
VE  = IE × RE
VB  = VE + VBE
VC  = VCC − IC × RC
VCE = VC − VE
```

### Region rules

| Condition | Region | Behaviour |
|---|---|---|
| `VTH ≤ VBE` | Cutoff | Currents set to zero, `VE = 0`, `VB = VTH`, `VC = VCE = VCC`, warning shown |
| `VCE ≤ 0.30 V` | Saturation | Solved with `VCE` fixed at `0.30 V`; `IC` comes from `RC`/`RE`, warning shown |
| otherwise | Forward-Active | Values shown normally |

Divider keeps the rules above. Fixed and Emitter follow the Lab 3 handout:
`IB ≤ 0` or `VCE ≤ 0.20 V` only adds a warning — the page never invents a
cutoff or saturation operating point for those modes.

In saturation the transistor is no longer a current source, so `IC = β × IB`
does not apply. The app solves the same circuit with `VCE = 0.30 V`:

```text
IE = IC + IB
VE = IE × RE
VC = VE + VCE(sat)
VTH = IB × RTH + VBE + VE
VCC = IC × RC + VCE(sat) + VE
```

This keeps every displayed value physical (`IC`, `VE`, and the dissipation stay
positive). If the supplied `VBE` makes that solution impossible (`IC ≤ 0`), the
app reports Cutoff instead of inventing values.

`VBE` outside `0.50–0.90 V` adds a warning but does not stop the calculation.
The `0.30 V` value is a model assumption and region threshold; it is not a
SPICE model.

## Validation rules

| Input | Rule |
|---|---|
| all | required, ASCII decimal/scientific notation only |
| `VCC` | `> 0` |
| `R1`, `R2`, `RC`, `RE` | `> 0` |
| `β` | `> 0` |
| `VBE` | `0 ≤ VBE < VCC` |
| unit | `Ω` or `kΩ` |

Invalid submissions return HTTP 400 and re-render the form with Thai field
errors; valid submissions return HTTP 200. Inputs whose result overflows the
floating-point range are rejected with a Thai error instead of rendering `nan`.

## Assumptions and limitations

- Constant `β` and constant `VBE`.
- No Early effect, leakage current, temperature drift, or component tolerance.
- Saturation assumes `VCE = 0.30 V`; `VBE(sat)` is not modelled separately.
- Local development server only.

## Commit protocol

The owner commits and pushes on branch `lab02-dc-bias`. The agent reports changed
files and test evidence but never runs `git commit` or `git push`.
