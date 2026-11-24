import unittest
from unittest.mock import patch

from app import create_app
from spice_engine import SpiceRunError

REFERENCE_FORM = {
    "vcc": "12", "r1": "100", "r2": "22", "rc": "2.2", "re": "1",
    "beta": "100", "vbe": "0.7", "r_unit": "kohm",
}


class WebTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True}).test_client()

    def test_get_index_renders_all_fields(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        for field in ("vcc", "r1", "r2", "rc", "re", "beta", "vbe"):
            self.assertIn(f'name="{field}"', response.get_data(as_text=True))

    def test_index_has_clickable_lab04_entry_card(self):
        response = self.client.get("/")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('class="lab-cta-link"', body)
        self.assertIn('href="/?view=spice"', body)
        self.assertIn("BJT CE Amplifier Simulator", body)

    def test_index_hides_old_hero_description_and_scope(self):
        response = self.client.get("/")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("คำนวณจุดทำงาน DC ของ NPN Common-Emitter", body)
        self.assertNotIn("ผลคำนวณแบบ Analytic", body)

    def test_post_calculate_renders_reference_values(self):
        response = self.client.post("/calculate", data=REFERENCE_FORM)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for expected in ("1.942", "9.294", "8.052", "1.230", "Forward-Active"):
            self.assertIn(expected, body)

    def test_post_root_alias_works(self):
        response = self.client.post("/", data=REFERENCE_FORM)
        self.assertEqual(response.status_code, 200)
        self.assertIn("1.230", response.get_data(as_text=True))

    def test_zero_resistance_returns_400_and_keeps_form(self):
        data = dict(REFERENCE_FORM, r1="0")
        response = self.client.post("/calculate", data=data)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("ความต้านทานต้องมากกว่า 0", body)
        self.assertIn('value="22"', body)

    def test_non_numeric_beta_returns_400(self):
        data = dict(REFERENCE_FORM, beta="abc")
        response = self.client.post("/calculate", data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("ต้องเป็นตัวเลข", response.get_data(as_text=True))

    def test_cutoff_post_shows_warning(self):
        data = dict(REFERENCE_FORM, vbe="2.5")
        response = self.client.post("/calculate", data=data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Cutoff", response.get_data(as_text=True))

    def test_invalid_unit_returns_400(self):
        data = dict(REFERENCE_FORM, r_unit="mohm")
        response = self.client.post("/calculate", data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("หน่วยความต้านทานไม่ถูกต้อง", response.get_data(as_text=True))

    def test_missing_unit_defaults_to_ohm(self):
        data = {k: v for k, v in REFERENCE_FORM.items() if k != "r_unit"}
        response = self.client.post("/calculate", data=data)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        # In ohms the reference resistors give IC = 1,229.858 mA; in kOhms,
        # 1.230 mA. Only the unit-sensitive value proves the default.
        self.assertIn("1,229.858", body)

    def test_saturation_post_reports_physical_operating_point(self):
        data = dict(REFERENCE_FORM, r1="10", r2="10", rc="10")
        response = self.client.post("/calculate", data=data)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Saturation", body)
        self.assertIn("0.300", body)
        self.assertNotIn("-215.250", body)

    def test_unrepresentable_result_returns_400_not_nan(self):
        data = dict(
            REFERENCE_FORM,
            vcc="1e308",
            r1="1e308",
            r2="1e308",
            rc="1e308",
            re="1e308",
            beta="1e308",
        )
        response = self.client.post("/calculate", data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("เกินขอบเขตตัวเลข", response.get_data(as_text=True))


SIM_FORM = {
    "analysis": "dc", "vcc": "12", "r1": "100", "r2": "22", "rc": "2.2",
    "re": "1", "rl": "10", "cin": "10", "cout": "10", "amp_mv": "10",
    "freq_khz": "1",
}

FAKE_DC_RESULT = {
    "analysis": "dc",
    "status": "success",
    "engine": "ngspice",
    "version": "ngspice-47 test build",
    "model": ".model QNPN NPN(IS=1E-14 BF=200 BR=0.1 VAF=100)",
    "netlist": "VCC vcc 0 DC 12\n.op\n.end\n",
    "log_excerpt": "Doing analysis at TEMP = 27.000000\n",
    "op": {
        "vb_v": 2.0476, "ve_v": 1.3859, "vc_v": 8.9652,
        "vce_v": 7.5793, "ic_ma": 1.4790, "ie_ma": 1.3859,
    },
    "ac": [],
    "ac_summary": {},
    "tran": {},
    "warnings": [],
}


class SpiceWebTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True}).test_client()

    def test_get_spice_page_has_all_fields_and_units(self):
        response = self.client.get("/?view=spice")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for field in ("analysis", "vcc", "r1", "r2", "rc", "re", "rl",
                      "cin", "cout", "amp_mv", "freq_khz"):
            self.assertIn(f'name="{field}"', body)
        for unit in ("V", "kΩ", "µF", "mV peak", "kHz"):
            self.assertIn(unit, body)
        self.assertIn("Run Simulation", body)
        self.assertIn('class="back-cta-link"', body)
        self.assertIn('href="/"', body)

    def test_spice_page_hides_old_hero_description_and_scope(self):
        response = self.client.get("/?view=spice")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("รันจำลองวงจร Common-Emitter ด้วย ngspice", body)
        self.assertNotIn("Server-rendered · ไม่ใช้ JavaScript", body)

    def test_invalid_re_returns_400_without_success_result(self):
        response = self.client.post("/simulate", data=dict(SIM_FORM, re="0"))
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("ข้อผิดพลาด", body)
        self.assertNotIn("ผลจาก ngspice (.op)", body)

    def test_engine_failure_returns_503_without_stale_result(self):
        with patch("app.run_simulation", side_effect=SpiceRunError("ไม่พบ ngspice")):
            response = self.client.post("/simulate", data=SIM_FORM)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 503)
        self.assertIn("ไม่พบ ngspice", body)
        self.assertNotIn("ผลจาก ngspice (.op)", body)

    def test_dc_success_shows_provenance_and_separate_models(self):
        with patch("app.run_simulation", return_value=FAKE_DC_RESULT):
            response = self.client.post("/simulate", data=SIM_FORM)
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("รันสำเร็จ", body)
        self.assertIn("ngspice-47 test build", body)
        self.assertIn("QNPN NPN(IS=1E-14 BF=200 BR=0.1 VAF=100)", body)
        self.assertIn("ผลจาก ngspice (.op)", body)
        self.assertIn("ค่าอ้างอิง Analytic จาก dc_bias.py", body)
        self.assertIn("8.965", body)


if __name__ == "__main__":
    unittest.main()
