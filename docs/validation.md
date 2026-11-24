# Validation Report — BJT Voltage-Divider DC Bias

วันที่: 2026-11-10

เอกสารนี้อธิบายการคำนวณอิสระด้วยมือสำหรับวงจรอ้างอิง และจับคู่ค่าที่ได้กับ
เทสต์ที่ยืนยันค่าเหล่านั้น ค่าอ้างอิงทั้งหมดคำนวณจากสมการ ไม่ได้ดึงจากโค้ดแอป

## วงจรอ้างอิง

| พารามิเตอร์ | ค่า |
|---|---|
| VCC | 12 V |
| R1 | 100 kΩ = 100,000 Ω |
| R2 | 22 kΩ = 22,000 Ω |
| RC | 2.2 kΩ = 2,200 Ω |
| RE | 1 kΩ = 1,000 Ω |
| β | 100 |
| VBE | 0.70 V |

## ขั้นที่ 1 — Thevenin equivalent ที่ Base

```text
VTH = VCC × R2 / (R1 + R2)
    = 12 × 22,000 / (100,000 + 22,000)
    = 264,000 / 122,000
    = 2.163934426 V

RTH = R1 × R2 / (R1 + R2)
    = 100,000 × 22,000 / 122,000
    = 2,200,000,000 / 122,000
    = 18,032.786885 Ω
```

## ขั้นที่ 2 — กระแสฐาน

```text
IB = (VTH − VBE) / (RTH + (β + 1) × RE)
   = (2.163934426 − 0.70) / (18,032.786885 + 101 × 1,000)
   = 1.463934426 / 119,032.786885
   = 0.000012298581 A
   = 12.298581 µA
```

## ขั้นที่ 3 — กระแส Collector และ Emitter

```text
IC = β × IB = 100 × 12.298581 µA = 1.229858 mA
IE = (β + 1) × IB = 101 × 12.298581 µA = 1.242157 mA
```

## ขั้นที่ 4 — แรงดันที่ขา

```text
VE = IE × RE = 1.242157 mA × 1,000 Ω = 1.242157 V
VB = VE + VBE = 1.242157 + 0.70 = 1.942157 V
VC = VCC − IC × RC = 12 − (1.229858 mA × 2,200 Ω) = 9.294312 V
VCE = VC − VE = 9.294312 − 1.242157 = 8.052155 V
```

## ผลรวม

| ปริมาณ | ค่าที่คำนวณมือ | เทสต์ที่ยืนยัน |
|---|---|---|
| VTH | 2.163934 V | `ReferenceCaseTests.test_intermediate_values_match_hand_calculation` |
| RTH | 18,032.787 Ω | `ReferenceCaseTests.test_intermediate_values_match_hand_calculation` |
| IB | 12.298581 µA | `ReferenceCaseTests.test_currents_match_hand_calculation` |
| IC | 1.229858 mA | `ReferenceCaseTests.test_currents_match_hand_calculation` |
| IE | 1.242157 mA | `ReferenceCaseTests.test_currents_match_hand_calculation` |
| VE | 1.242157 V | `ReferenceCaseTests.test_voltages_match_hand_calculation` |
| VB | 1.942157 V | `ReferenceCaseTests.test_voltages_match_hand_calculation` |
| VC | 9.294312 V | `ReferenceCaseTests.test_voltages_match_hand_calculation` |
| VCE | 8.052155 V | `ReferenceCaseTests.test_voltages_match_hand_calculation` |

## ตัวอย่าง Saturation ที่คำนวณมือ

Saturation ไม่ใช้ `IC = β × IB` เพราะทรานซิสเตอร์ไม่ทำหน้าที่เป็นแหล่งกระแส
แบบจำลองกำหนด `VCE = 0.30 V` แล้วแก้สมการวงจรเดียวกัน

วงจร: `VCC = 12 V`, `R1 = R2 = RC = 10 kΩ`, `RE = 1 kΩ`, `β = 100`,
`VBE = 0.70 V` → `VTH = 6 V`, `RTH = 5 kΩ`

```text
VTH = IB × RTH + VBE + IE × RE
VCC = IC × RC + VCE(sat) + IE × RE
IE  = IC + IB
```

แทน `IC = (11.7 − IE × 1,000) / 10,000` และ
`IB = (5.3 − IE × 1,000) / 5,000` ลงใน `IE = IC + IB`:

```text
10,000 × IE = (11.7 − 1,000 × IE) + 2 × (5.3 − 1,000 × IE)
13,000 × IE = 22.3
IE = 1.715384615 mA
IC = (11.7 − 1.715384615) / 10,000 = 0.998461538 mA
IB = (5.3 − 1.715384615) / 5,000  = 0.716923077 mA
```

```text
VE  = IE × RE = 1.715384615 V
VB  = VE + VBE = 2.415384615 V
VC  = VE + VCE(sat) = 2.015384615 V
VCE = 0.300 V
P   = VCE × IC = 0.299538 mW
βforced = IC / IB ≈ 1.39  (ไม่เท่ากับ β = 100)
```

ตรวจ KVL ฝั่ง collector: `VC = 12 − 0.998461538 mA × 10 kΩ = 2.015384615 V` ✓

| ปริมาณ | ค่าที่คำนวณมือ | เทสต์ที่ยืนยัน |
|---|---|---|
| IC | 0.998462 mA | `SaturationSolutionTests.test_saturation_currents_match_hand_calculation` |
| IB | 0.716923 mA | `SaturationSolutionTests.test_saturation_currents_match_hand_calculation` |
| IE | 1.715385 mA | `SaturationSolutionTests.test_saturation_currents_match_hand_calculation` |
| VE | 1.715385 V | `SaturationSolutionTests.test_saturation_voltages_match_hand_calculation` |
| VB | 2.415385 V | `SaturationSolutionTests.test_saturation_voltages_match_hand_calculation` |
| VC | 2.015385 V | `SaturationSolutionTests.test_saturation_voltages_match_hand_calculation` |
| VCE | 0.300 V | `SaturationSolutionTests.test_saturation_voltages_match_hand_calculation` |

## เอกลักษณ์ที่ตรวจเพิ่ม

ใน active/saturation:

```text
IE = IC + IB
VB = VE + VBE
VC = VCC − IC × RC
VCE = VC − VE
```

ใน cutoff ไม่ตรวจ `VB = VE + VBE` เพราะเป็นความไม่ต่อเนื่องของแบบจำลอง
(`IB = IC = IE = 0`, `VE = 0`, `VB = VTH`) — ตรวจด้วย
`RegionTests.test_cutoff_does_not_assert_base_emitter_identity`

## หลักฐานการรัน

```text
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Ran 43 tests
OK
```

## ข้อจำกัด

- ค่า β และ VBE ถือว่าคงที่
- ไม่คิด Early effect, กระแสรั่ว, อุณหภูมิ, หรือ tolerance
- Saturation กำหนด `VCE = 0.30 V` คงที่ (ไม่ได้แยก `VBE(sat)`) และ
  `IC` มาจาก `RC`/`RE` ไม่ได้มาจาก `β`

## Lab 03 — ผลตรวจ A1–A5 ผ่าน Browser

วันที่: 2026-11-17
เงื่อนไขร่วม: `VCC = 12 V`, `RC = 2.2 kΩ`, `β = 100`, `VBE = 0.70 V`
เกณฑ์: `|ΔIC| ≤ 0.01 mA` และ `|ΔVCE| ≤ 0.02 V` เทียบค่าอ้างอิงก่อนปัดเศษ
ความละเอียดที่ฟอร์มแสดง: 3 ตำแหน่งทศนิยม (ละเอียดกว่าเกณฑ์ 2 ตำแหน่ง)
วิธีตรวจ: OpenCode Browser tools (เปิดหน้าเว็บจริง กรอกฟอร์ม ส่งฟอร์ม แล้วอ่านค่า)

| กรณี | โหมดและอินพุต | ค่าอ้างอิง (คำนวณมือ) | เห็นบนหน้าเว็บ | Δ | สถานะ |
|---|---|---|---|---|---|
| A1 | Divider · R1=100 kΩ, R2=22 kΩ, RE=1 kΩ | IC 1.229858 mA · VCE 8.052155 V | IC 1.230 mA · VCE 8.052 V | 0.000 / 0.000 | ผ่าน (ตรงกับ Lab 2) |
| A2 | Fixed · RB=1 MΩ (1000 kΩ) | IC 1.130000 mA · VCE 9.514000 V | IC 1.130 mA · VCE 9.514 V | 0.000 / 0.000 | ผ่าน |
| A3 | Emitter · RB=1 MΩ, RE=1 kΩ | IC 1.026344 mA · VCE 8.705437 V | IC 1.026 mA · VCE 8.705 V | 0.0003 / 0.0004 | ผ่าน |
| A4 | Emitter · RB=1 MΩ, RE=2 kΩ | IC 0.940100 mA · VCE 8.032780 V | IC 0.940 mA · VCE 8.033 V | 0.0001 / 0.0002 | ผ่าน (IC ลดจาก A3 ตามที่ทำนาย) |
| A5 | Fixed · RB=0 | ต้องแจ้งข้อผิดพลาด | "ความต้านทานต้องมากกว่า 0 Ω" ไม่แสดงผลลัพธ์เดิม | — | ผ่าน |

รายละเอียด A2–A4 (ค่าที่หน้าเว็บแสดง):

```text
A2 Fixed   RB=1 MΩ          IB=11.300 µA  IC=1.130 mA  IE=1.141 mA  VE=0.000 V  VB=0.700 V  VC=9.514 V  VCE=9.514 V
A3 Emitter RB=1 MΩ, RE=1 kΩ IB=10.263 µA  IC=1.026 mA  IE=1.037 mA  VE=1.037 V  VB=1.737 V  VC=9.742 V  VCE=8.705 V
A4 Emitter RB=1 MΩ, RE=2 kΩ IB= 9.401 µA  IC=0.940 mA  IE=0.950 mA  VE=1.899 V  VB=2.599 V  VC=9.932 V  VCE=8.033 V
```

ตรวจเพิ่ม: `GET /?mode=foo` ตอบ 400 พร้อมข้อความ "โหมดไบอัสไม่ถูกต้อง"
และไม่เดาเป็น Divider

Playwright MCP: **NOT RUN** — session นี้ใช้ Browser tools ของ OpenCode Desktop
(ตามวิธีสำรองในใบงาน) เพราะยังไม่ได้ตั้งค่า Playwright MCP ใน `opencode.json`

---

# Lab 04 — BJT CE Amplifier Simulator (ngspice)

วันที่: 2026-11-24

## สรุปแผน integration (ก่อนเขียนโค้ด)

1. ใช้ `dc_bias.py` และเทสต์ Lab 3 ต่อไปโดยไม่เปลี่ยนพฤติกรรม
2. เพิ่ม `spice_engine.py`: รับ/ตรวจข้อมูล → สร้าง netlist ใหม่ทุกครั้ง → เรียก
   `ngspice_con.exe -b -o run.log -r run.raw` ใน temp dir → อ่าน raw จริง
3. เพิ่ม `plots.py`: แปลงจุดข้อมูลจาก raw เป็น SVG ฝั่งเซิร์ฟเวอร์เท่านั้น
4. เพิ่ม `/simulate` และหน้า `templates/spice.html` แสดงสถานะ engine/model/log
   และแยกตาราง Analytic ออกจากผล SPICE อย่างชัดเจน
5. ทดสอบ unit + real smoke run + browser acceptance B1–B8 บันทึกในไฟล์นี้

ขอบเขต Lab 04 ได้รับการยืนยันจากเจ้าของ repo แล้ว (คำขอ "ทำตามใบงาน Lab 04
และติดตั้งสิ่งที่จำเป็นได้เลย") จึงแก้ไข `AGENTS.md` ให้ตรงตามขอบเขตใหม่

## เครื่องยนต์และโมเดลที่ใช้จริง

| รายการ | ค่าที่ตรวจแล้ว |
|---|---|
| Engine | ngspice console 64-bit Windows |
| Version | `ngspice-47 ... ** Compiled with KLU Direct Linear Solver ** The U. C. Berkeley CAD Group`, build `Aug 11 2026 13:55:25` |
| Binary | `%LOCALAPPDATA%\Programs\Spice64\bin\ngspice_con.exe` |
| BJT model | `.model QNPN NPN(IS=1E-14 BF=200 BR=0.1 VAF=100)` |
| Batch command | `ngspice_con.exe -b -o run.log -r run.raw circuit.cir` |
| Directive | `.op`, `.ac dec 20 10 10Meg`, `.tran 1u 5m 0` (TSTEP ต้อง > 0) |

Smoke run ก่อน integration: netlist อ้างอิง VCC 12 V, R1 100 kΩ, R2 22 kΩ,
RC 2.2 kΩ, RE 1 kΩ, RL 10 kΩ, Cin/Cout 10 µF, source 10 mV peak/1 kHz
ให้ `.op` node voltages `base 2.04761 V`, `collector 8.96523 V`,
`emitter 1.38589 V` และ raw file มี 3 sections (AC 121 points, OP 1 point,
Transient 5008 points) — หลักฐาน: `ngspice-47_64.7z` ที่ดาวน์โหลดจริง,
`ce_test.log`, `ce_test.raw` ใน temp folder ของ session นี้

> แก้ไข: ค่า `.op` ข้างต้นมาจาก smoke netlist ที่ใช้ `.tran 1u 5m 0` และไม่มี
> bypass capacitor ค่าที่แสดงบนหน้าเว็บต้องอ่านจาก result ของ run นั้น ๆ เสมอ

## Browser acceptance B1–B8 (Lab 04)

วิธี: OpenCode in-app Browser tools (Navigate → Snapshot → Fill → Click →
Snapshot → Read values → Compare → Screenshot) บน Flask จริงที่
`http://127.0.0.1:5000/?view=spice`. Playwright MCP ไม่ได้ตั้งค่าใน session นี้
จึงบันทึกตามความจริงว่าใช้ Browser tools ของ OpenCode แทน (ตามวิธีสำรองของใบงาน)
และจะไม่กล่าวอ้างว่าเป็นผล Playwright MCP

ตารางด้านล่างเป็น **ผลจริงจากการรัน browser** บน Flask PID 2860 ที่
`http://127.0.0.1:5000/`, ภายใน session เดียวกัน

| Case | Method | Input | Expected/Reference | Observed | Evidence | Status |
|---|---|---|---|---|---|---|
| B1 | OpenCode Browser → form submit จริง | Divider defaults; Fixed RB=1000 kΩ; Emitter RB=1000 kΩ, RE=1 kΩ | ตรง A1–A3 ในไฟล์นี้ และสลับโหมดได้ | Divider IC 1.230 mA / VCE 8.052 V; Fixed IC 1.130 mA / VCE 9.514 V; Emitter IC 1.026 mA / VCE 8.705 V; ทุกหน้า POST สำเร็จ | Snapshot accessibility tree ของแต่ละโหมด + network 200 | PASS |
| B2 | Browser POST `/simulate` analysis=dc | CE reference defaults | แสดง VB/VE/VC/VCE/IC พร้อมหน่วย, status, engine, model, log | Badge "รันสำเร็จ"; VB 2.048 V, VE 1.386 V, VC 8.965 V, VCE 7.579 V, IC 1.379 mA, IE 1.386 mA; engine `ngspice-47`; model ตามตารางข้างบน | Snapshot + `<details>` netlist/log จริง; screenshot `...835cdfb0-efae-4f93-a13c-695eb47c5eee\0\screenshot.jpeg` | PASS |
| B3 | Browser POST เปลี่ยน RE เดี่ยว ๆ | RE = 1 kΩ → 2 kΩ (DC) | `.op` เปลี่ยนตาม simulation ไม่ค้างค่าเดิม | IC 1.379 → 0.726 mA; VC 8.965 → 10.403 V; VB 2.048 → 2.103 V; VE 1.386 → 1.459 V | Snapshot ก่อน/หลังจาก run จริง 2 ครั้ง | PASS |
| B4 | Browser POST analysis=ac | defaults (RE=1 kΩ) | Bode: frequency Hz, gain dB, phase ° จาก raw จริง | SVG มีแกน `Frequency (Hz)`, `Gain (dB)`, `Phase (°)`; midband gain 4.913 dB; phase @1 kHz −179.870°; f3db ต่ำ/สูง = "not determined in sweep range" และ caption แสดงข้อความเดียวกัน; polyline มี y 128.42–231.67 px (ไม่แบนที่ขอบบน) | Snapshot ของ SVG + ตาราง summary + screenshot `...18237c43-f787-417d-84e5-58d5635e4607\0\screenshot.jpeg` | PASS |
| B5 | Browser POST analysis=transient | 10 mV peak, 1 kHz | Vin/Vout vs time ms พร้อมหน่วย และกลับเฟส | 5008 points; Vin p-p 0.020 V; Vout p-p 0.035 V; phase "กลับเฟส (inverted)"; แกน 0–5 ms และ −0.02…0.02 V; waveform มองเห็นทั้งสองเส้น | Snapshot + screenshot `...b96f0271-8c9d-4046-b97f-d67576f4d39d\0\screenshot.jpeg` | PASS |
| B6 | Browser POST เปลี่ยน source | amplitude 10 → 20 mV peak (freq 1 kHz คงที่) | waveform เปลี่ยนตาม input ไม่ใช่ hard-code | Vin p-p 0.020 → 0.040 V; Vout p-p 0.035 → 0.070 V; ยัง inverted; จุด 5008 เท่าเดิม; แกนแรงดันขยายเป็น ±0.04 V | Snapshot + screenshot `...f3f1b894-8138-4382-be35-6d44a4561641\0\screenshot.jpeg` เทียบกับ B5 | PASS |
| B7 | Browser POST ค่าผิด | RE = 0 | error ชัดเจน ไม่แสดง Success/กราฟเก่า | HTTP 400; badge "ข้อผิดพลาด"; alert "ไม่สามารถรันการจำลองได้ / ตรวจสอบข้อมูลนำเข้าก่อนรัน ngspice"; field error "ต้องมากกว่า 0"; ไม่มีตาราง `.op` ค้าง | network.list status 400 + `evaluate` อ่าน `.spice-alert` และ `.field-error` | PASS |
| B7b | Unit test (ไม่ใช่ browser) | `NGSPICE_PATH` ผิด / engine หาย | 503 ไม่ใช่ Success | `SpiceWebTests.test_engine_failure_returns_503_without_stale_result` ผ่าน | ผล `unittest discover` ด้านล่าง | PASS (unit) / NOT RUN (browser) |
| B8a | Browser desktop viewport 1296×841 | หน้า `/?view=spice` หลังรัน AC/DC | หน่วย/ปุ่ม/กราฟอ่านง่าย ไม่ตัดเนื้อหา | ฟอร์ม 2 คอลัมน์, ปุ่ม Run Simulation, หน่วย V/kΩ/µF/mV peak/kHz, กราฟ SVG แสดงครบ; ไม่มี console error | Snapshot + desktop fullPage screenshot (3 ไฟล์ตาม B2/B5/B6) | PASS |
| B8b | Browser mobile viewport | พยายาม `window.resizeTo(390,844)` | หน้า stack ทั้งหมด ไม่ตัดเนื้อหา | in-app browser ไม่มีการจำลอง viewport; `innerWidth` ยังเป็น 1296 หลัง resizeTo จึงไม่สามารถยืนยัน media query ≤760px ได้ | `evaluate` ก่อน/หลัง resize | NOT RUN (เครื่องมือไม่รองรับ) |

หลักฐาน screenshot เป็น server-local capture ของ OpenCode Desktop session นี้
(ไม่ได้ commit ลง repo เพื่อหลีกเลี่ยงไฟล์ขนาดใหญ่); ตำแหน่งเต็มอยู่ใต้
`C:\Users\b6809195\.cache\opencode\browser-exports\50303e53b5ef1f278c1b53e49a6a64daf051a3d72d2da09bc4b46ebee5c51a40\`

## กราฟ: bug ที่พบหลังตรวจรอบแรกและแก้แล้ว

รอบแรก polyline ถูก clamp ไว้ที่ `y=52` ทั้งเส้น เพราะตัวแปร `bottom` ถูกใช้ทั้ง
เป็น margin และพิกัดล่างของกรอบ plot ทำให้กราฟ AC/Transient มีแกนแต่เส้นข้อมูล
แบนติดขอบบน. แก้โดยแยก `plot_bottom = h - bottom` และใช้ค่านั้นเป็นพิกัดล่าง
พร้อมปรับ padding ของแกน Transient ไม่ให้คงที่ 0.2 V (ซึ่งทำให้สัญญาณ mV
ถูกบีบจนมองไม่เห็น). เพิ่ม `tests/test_plots.py` ตรวจว่า polyline ใช้พื้นที่
แนวตั้งจริงและมีข้อความ "ไม่มีข้อมูลจากการรันจริง" เมื่อข้อมูลว่าง.

## ผลรันเทสต์หลังแก้ไขสุดท้าย

```text
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Ran 81 tests
OK
```

รวม `tests/test_spice_engine.py` (netlist/parse/validation/error แบบไม่ต้องมี
ngspice), `tests/test_web.py` (HTTP success/error ของ `/simulate`) และ
`tests/test_plots.py` (SVG geometry/no-data) โดยไม่เปลี่ยนพฤติกรรมของ
`tests/test_dc_bias.py` หรือ `dc_bias.py`

ข้อจำกัดที่ต้องระบุเสมอ: ผล Analytic ใช้ β/VBE คงที่และไม่มี Early effect,
ส่วน ngspice ใช้ Gummel-Poon จึงไม่บังคับให้ตัวเลขเท่ากัน; ถ้า AC ไม่มีจุดตัด
−3 dB ให้รายงาน "not determined in sweep range" ไม่ใช่ตัวเลขที่แต่งขึ้น

