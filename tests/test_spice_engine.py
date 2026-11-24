"""Unit tests for the Lab 4 ngspice adapter.

These tests do not require ngspice to be installed: the engine process is
faked with a small subprocess stub that writes an ASCII raw file.
"""

import math
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import spice_engine as se


SIM_FORM = {
    "vcc": "12", "r1": "100", "r2": "22", "rc": "2.2", "re": "1",
    "rl": "10", "cin": "10", "cout": "10", "amp_mv": "10",
    "freq_khz": "1", "analysis": "dc",
}


def raw_sample() -> str:
    """A tiny, handcrafted ASCII raw file with AC, OP and transient plots."""
    return "\n".join([
        "Title: * sample",
        "Date: Tue Nov 24 00:00:00 2026",
        "Command: ngspice-47, Build Aug 11 2026",
        "Plotname: AC Analysis",
        "Flags: complex",
        "No. Variables: 3",
        "No. Points: 3",
        "Variables:",
        "0\tfrequency\tfrequency\tgrid=3",
        "1\tv(vin)\tvoltage",
        "2\tv(vout)\tvoltage",
        "Values:",
        "0\t1.000000000000000e+01,0.000000000000000e+00",
        "\t1.000000000000000e+00,0.000000000000000e+00",
        "\t1.000000000000000e-01,0.000000000000000e+00",
        "1\t1.000000000000000e+03,0.000000000000000e+00",
        "\t1.000000000000000e+00,0.000000000000000e+00",
        "\t-1.000000000000000e+00,0.000000000000000e+00",
        "2\t1.000000000000000e+07,0.000000000000000e+00",
        "\t1.000000000000000e+00,0.000000000000000e+00",
        "\t1.000000000000000e-02,0.000000000000000e+00",
        "Title: * sample",
        "Date: Tue Nov 24 00:00:00 2026",
        "Command: ngspice-47, Build Aug 11 2026",
        "Plotname: Operating Point",
        "Flags: real",
        "No. Variables: 4",
        "No. Points: 1",
        "Variables:",
        "0\tv(vcc)\tvoltage",
        "1\tv(base)\tvoltage",
        "2\tv(emitter)\tvoltage",
        "3\tv(collector)\tvoltage",
        "Values:",
        "0\t1.200000000000000e+01",
        "\t1.942000000000000e+00",
        "\t1.242000000000000e+00",
        "\t9.294000000000000e+00",
        "Title: * sample",
        "Date: Tue Nov 24 00:00:00 2026",
        "Command: ngspice-47, Build Aug 11 2026",
        "Plotname: Transient Analysis",
        "Flags: real",
        "No. Variables: 3",
        "No. Points: 3",
        "Variables:",
        "0\ttime\ttime",
        "1\tv(vin)\tvoltage",
        "2\tv(vout)\tvoltage",
        "Values:",
        "0\t0.000000000000000e+00",
        "\t1.000000000000000e-02",
        "\t-5.000000000000000e-01",
        "1\t1.000000000000000e-03",
        "\t0.000000000000000e+00",
        "\t-4.000000000000000e-01",
        "2\t2.000000000000000e-03",
        "\t-1.000000000000000e-02",
        "\t5.000000000000000e-01",
        "",
    ])


def fake_subprocess(raw_text: str | None = None, log_text: str = "ngspice ok",
                    returncode: int = 0, create_raw: bool = True):
    """Return a stub with subprocess.run's signature that writes the output files."""
    def run(cmd, **kwargs):
        log_path = Path(cmd[3])
        raw_path = Path(cmd[5])
        log_path.write_text(log_text, encoding="utf-8")
        if create_raw:
            raw_path.write_text(
                raw_sample() if raw_text is None else raw_text, encoding="utf-8"
            )
        return subprocess.CompletedProcess(cmd, returncode, "ngspice-47 banner", "")

    return run


class ParseSimInputsTests(unittest.TestCase):
    def test_empty_form_uses_reference_defaults(self):
        self.assertEqual(se.parse_sim_inputs({}), dict(se.SIM_DEFAULTS))

    def test_reference_form_converts_units(self):
        parsed = se.parse_sim_inputs(SIM_FORM)
        self.assertEqual(parsed["r1_k"], 100.0)
        self.assertEqual(parsed["rc_k"], 2.2)
        self.assertEqual(parsed["cin_uf"], 10.0)
        self.assertEqual(parsed["amp_mv"], 10.0)
        self.assertEqual(parsed["freq_khz"], 1.0)
        self.assertEqual(parsed["analysis"], "dc")

    def test_surrounding_whitespace_and_analysis_case(self):
        form = dict(SIM_FORM, vcc=" 12 ", analysis=" AC ")
        self.assertEqual(se.parse_sim_inputs(form)["analysis"], "ac")
        self.assertEqual(se.parse_sim_inputs(form)["vcc"], 12.0)

    def test_non_numeric_thai_digits_and_injection_are_rejected(self):
        for field, bad in (("vcc", "abc"), ("r1", "๑๒"), ("re", "1; rm -rf")):
            with self.subTest(field=field):
                with self.assertRaises(se.SimInputError) as ctx:
                    se.parse_sim_inputs(dict(SIM_FORM, **{field: bad}))
                self.assertIn(field, ctx.exception.errors)
                self.assertTrue(ctx.exception.errors[field])

    def test_out_of_range_values_are_rejected(self):
        cases = {"vcc": "60", "rc": "0", "cin": "-1", "amp_mv": "6000",
                 "freq_khz": "200000"}
        for field, bad in cases.items():
            with self.subTest(field=field):
                with self.assertRaises(se.SimInputError) as ctx:
                    se.parse_sim_inputs(dict(SIM_FORM, **{field: bad}))
                self.assertIn(field, ctx.exception.errors)

    def test_non_finite_and_invalid_analysis_are_rejected(self):
        with self.assertRaises(se.SimInputError) as ctx:
            se.parse_sim_inputs(dict(SIM_FORM, vcc="1e400"))
        self.assertIn("vcc", ctx.exception.errors)
        with self.assertRaises(se.SimInputError) as ctx:
            se.parse_sim_inputs(dict(SIM_FORM, analysis="sweep"))
        self.assertIn("analysis", ctx.exception.errors)

    def test_all_bad_fields_are_reported_together(self):
        with self.assertRaises(se.SimInputError) as ctx:
            se.parse_sim_inputs(dict(SIM_FORM, vcc="abc", r2="abc"))
        self.assertEqual(set(ctx.exception.errors), {"vcc", "r2"})


class NetlistTests(unittest.TestCase):
    def test_dc_netlist_has_validated_values_and_no_sweep_directives(self):
        values = se.parse_sim_inputs(dict(SIM_FORM, r1="47", amp_mv="20", freq_khz="2.5"))
        netlist = se._build_netlist(values)
        self.assertIn("VCC vcc 0 DC 12", netlist)
        self.assertIn("R1 vcc base 47k", netlist)
        self.assertIn("VIN vin 0 DC 0 AC 0.02 SIN(0 0.02 2500)", netlist)
        self.assertIn("CIN vin base 10u", netlist)
        self.assertIn("COUT collector vout 10u", netlist)
        self.assertIn(se.MODEL, netlist)
        self.assertIn(".op", netlist)
        self.assertNotIn(".ac ", netlist)
        self.assertNotIn(".tran", netlist)
        self.assertTrue(netlist.rstrip().endswith(".end"))

    def test_ac_netlist_has_correct_decade_sweep(self):
        netlist = se._build_netlist(se.parse_sim_inputs(dict(SIM_FORM, analysis="ac")))
        self.assertIn(".ac dec 20 10 10Meg", netlist)
        self.assertNotIn(".tran", netlist)

    def test_tran_netlist_has_positive_time_step(self):
        netlist = se._build_netlist(
            se.parse_sim_inputs(dict(SIM_FORM, analysis="transient"))
        )
        self.assertIn(".tran 1u 5m 0", netlist)
        self.assertNotIn(".ac ", netlist)

    def test_current_derivation_is_documented_in_netlist(self):
        netlist = se._build_netlist(se.parse_sim_inputs(SIM_FORM))
        self.assertIn("(VCC - VC)/RC(kohm)", netlist)
        self.assertIn("VE/RE(kohm)", netlist)


class RawParsingTests(unittest.TestCase):
    def test_parse_all_sections(self):
        sections = se._parse_raw_text(raw_sample())
        self.assertEqual(
            [s["plotname"] for s in sections],
            ["AC Analysis", "Operating Point", "Transient Analysis"],
        )
        ac = se._section_by_plotname(sections, "AC Analysis")
        self.assertEqual(ac["flags"], "complex")
        self.assertEqual(ac["variables"], ["frequency", "v(vin)", "v(vout)"])
        self.assertEqual(len(ac["points"]), 3)
        self.assertEqual(ac["points"][1][2], complex(-1.0, 0.0))
        op = se._section_by_plotname(sections, "Operating Point")
        self.assertEqual(op["flags"], "real")
        self.assertEqual(len(op["points"]), 1)
        self.assertEqual(op["points"][0][3], 9.294)
        tran = se._section_by_plotname(sections, "Transient Analysis")
        self.assertEqual(tran["variables"][0], "time")
        self.assertEqual(tran["points"][2][0], 0.002)

    def test_missing_variable_and_missing_section_fail_loudly(self):
        broken = raw_sample().replace("2\tv(vout)\tvoltage", "2\tv(nope)\tvoltage", 1)
        sections = se._parse_raw_text(broken)
        ac = se._section_by_plotname(sections, "AC Analysis")
        with self.assertRaises(se.SpiceRunError):
            se._values_for(ac, "v(vout)")
        with self.assertRaises(se.SpiceRunError):
            se._section_by_plotname(sections, "Distortion Analysis")

    def test_malformed_point_count_fails_loudly(self):
        broken = raw_sample().replace("No. Points: 3", "No. Points: 4", 1)
        with self.assertRaises(se.SpiceRunError):
            se._parse_raw_text(broken)


class AnalysisMathTests(unittest.TestCase):
    def setUp(self):
        self.sections = se._parse_raw_text(raw_sample())
        self.values = se.parse_sim_inputs(SIM_FORM)

    def test_ac_gain_and_phase_use_complex_raw_values(self):
        rows = se._ac_rows(se._section_by_plotname(self.sections, "AC Analysis"))
        self.assertAlmostEqual(rows[0]["gain_db"], -20.0)
        self.assertAlmostEqual(rows[0]["phase_deg"], 0.0)
        self.assertAlmostEqual(rows[1]["gain_db"], 0.0)
        self.assertAlmostEqual(abs(rows[1]["phase_deg"]), 180.0)
        self.assertEqual(rows[1]["freq_hz"], 1000.0)

    def test_ac_summary_and_minus_3db_crossings(self):
        rows = se._ac_rows(se._section_by_plotname(self.sections, "AC Analysis"))
        summary = se._summarize_ac(rows)
        self.assertAlmostEqual(summary["midband_gain_db"], 0.0)
        self.assertAlmostEqual(abs(summary["phase_1khz_deg"]), 180.0)
        self.assertAlmostEqual(summary["f3db_low_hz"], 851.5, delta=1.0)
        self.assertAlmostEqual(summary["f3db_high_hz"], 750925.0, delta=100.0)

    def test_ac_summary_reports_unresolved_crossings(self):
        rows = [
            {"freq_hz": 10.0, "gain_db": 0.0, "phase_deg": 0.0},
            {"freq_hz": 1000.0, "gain_db": 0.0, "phase_deg": 0.0},
            {"freq_hz": 100000.0, "gain_db": 0.0, "phase_deg": 0.0},
        ]
        summary = se._summarize_ac(rows)
        self.assertEqual(summary["f3db_low_hz"], se.NO_CROSSING)
        self.assertEqual(summary["f3db_high_hz"], se.NO_CROSSING)

    def test_op_currents_are_derived_from_rc_and_re(self):
        op = se._op_from_section(
            se._section_by_plotname(self.sections, "Operating Point"), self.values
        )
        self.assertAlmostEqual(op["vb_v"], 1.942)
        self.assertAlmostEqual(op["ve_v"], 1.242)
        self.assertAlmostEqual(op["vc_v"], 9.294)
        self.assertAlmostEqual(op["vce_v"], 8.052)
        self.assertAlmostEqual(op["ic_ma"], (12.0 - 9.294) / 2.2, places=5)
        self.assertAlmostEqual(op["ie_ma"], 1.242 / 1.0, places=5)

    def test_tran_phase_and_peak_to_peak(self):
        tran = se._tran_from_section(
            se._section_by_plotname(self.sections, "Transient Analysis"), self.values
        )
        self.assertEqual(tran["phase"], "inverted")
        self.assertEqual(tran["points"], 3)
        self.assertAlmostEqual(tran["vin_pp_v"], 0.02)
        self.assertAlmostEqual(tran["vout_pp_v"], 1.0)
        self.assertEqual(tran["time_ms"], [0.0, 1.0, 2.0])

    def test_downsample_limits(self):
        long_rows = [{"i": i} for i in range(1000)]
        ac = se._downsample(long_rows, se.MAX_AC_POINTS)
        tran = se._downsample(long_rows, se.MAX_TRAN_POINTS)
        self.assertEqual(len(ac), se.MAX_AC_POINTS)
        self.assertEqual(len(tran), se.MAX_TRAN_POINTS)
        self.assertEqual(ac[0], {"i": 0})
        self.assertEqual(ac[-1], {"i": 999})
        self.assertEqual(len({row["i"] for row in ac}), len(ac))


class RunSimulationTests(unittest.TestCase):
    def test_success_dc_uses_real_raw_op_data(self):
        with mock.patch.object(se.subprocess, "run", fake_subprocess()):
            result = se.run_simulation(se.parse_sim_inputs(SIM_FORM))
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["engine"], "ngspice")
        self.assertTrue(result["version"].startswith("ngspice-47"))
        self.assertEqual(result["analysis"], "dc")
        self.assertAlmostEqual(result["op"]["ic_ma"], 1.23, places=4)
        self.assertEqual(result["ac"], [])
        self.assertEqual(result["ac_summary"], {})
        self.assertEqual(result["tran"], {})
        self.assertIsInstance(result["warnings"], list)
        self.assertTrue(all(isinstance(w, str) for w in result["warnings"]))

    def test_success_ac_uses_sweep_and_returns_summary(self):
        form = dict(SIM_FORM, analysis="ac")
        with mock.patch.object(se.subprocess, "run", fake_subprocess()):
            result = se.run_simulation(se.parse_sim_inputs(form))
        self.assertEqual(len(result["ac"]), 3)
        self.assertAlmostEqual(result["ac"][0]["gain_db"], -20.0)
        self.assertIn("f3db_low_hz", result["ac_summary"])
        self.assertEqual(result["tran"], {})

    def test_success_transient_uses_raw_waveforms(self):
        form = dict(SIM_FORM, analysis="transient")
        with mock.patch.object(se.subprocess, "run", fake_subprocess()):
            result = se.run_simulation(se.parse_sim_inputs(form))
        self.assertEqual(result["tran"]["phase"], "inverted")
        self.assertEqual(result["tran"]["points"], 3)
        self.assertEqual(result["ac"], [])
        self.assertEqual(result["ac_summary"], {})

    def test_log_excerpt_is_bounded(self):
        long_log = "芳香 warning\n" * 1000
        with mock.patch.object(se.subprocess, "run", fake_subprocess(log_text=long_log)):
            result = se.run_simulation(se.parse_sim_inputs(SIM_FORM))
        self.assertLessEqual(len(result["log_excerpt"]), se.LOG_CHARS)

    def test_engine_missing_nonzero_exit_and_empty_raw_raise(self):
        values = se.parse_sim_inputs(SIM_FORM)
        missing = "C:/definitely/not/here/ngspice.exe"
        with mock.patch.object(se.subprocess, "run", side_effect=FileNotFoundError()):
            with self.assertRaises(se.SpiceRunError):
                se.run_simulation(values, ngspice_path=missing)
        with mock.patch.object(se.subprocess, "run", fake_subprocess(returncode=1)):
            with self.assertRaises(se.SpiceRunError):
                se.run_simulation(values, ngspice_path="ngspice")
        with mock.patch.object(
            se.subprocess, "run", fake_subprocess(create_raw=False)
        ):
            with self.assertRaises(se.SpiceRunError):
                se.run_simulation(values, ngspice_path="ngspice")

    def test_timeout_raises(self):
        values = se.parse_sim_inputs(SIM_FORM)
        with mock.patch.object(
            se.subprocess, "run",
            side_effect=subprocess.TimeoutExpired(["ngspice"], se.TIMEOUT_S),
        ):
            with self.assertRaises(se.SpiceRunError):
                se.run_simulation(values, ngspice_path="ngspice")

    def test_invalid_values_raise_before_engine_is_called(self):
        with mock.patch.object(se.subprocess, "run") as run:
            with self.assertRaises(se.SimInputError):
                se.run_simulation(dict(se.SIM_DEFAULTS, vcc=-3.0))
            run.assert_not_called()

    def test_workdir_is_cleaned_up_after_run(self):
        with tempfile.TemporaryDirectory() as parent:
            with mock.patch.object(se.subprocess, "run", fake_subprocess()):
                se.run_simulation(se.parse_sim_inputs(SIM_FORM), workdir=parent)
            self.assertEqual(list(Path(parent).iterdir()), [])


class FindNgspiceTests(unittest.TestCase):
    def test_env_path_wins_and_directory_is_accepted(self):
        with tempfile.TemporaryDirectory() as parent:
            binary = Path(parent) / "ngspice_con.exe"
            binary.write_text("fake", encoding="ascii")
            with mock.patch.dict(os.environ, {"NGSPICE_PATH": str(parent)}):
                with mock.patch.object(se.shutil, "which", return_value=None):
                    self.assertEqual(se.find_ngspice(), str(binary))
            with mock.patch.dict(os.environ, {"NGSPICE_PATH": str(binary)}):
                self.assertEqual(se.find_ngspice(), str(binary))

    def test_returns_none_when_nothing_is_found(self):
        with mock.patch.dict(os.environ, {"NGSPICE_PATH": ""}):
            with mock.patch.object(se.shutil, "which", return_value=None):
                with mock.patch.object(Path, "is_file", return_value=False):
                    self.assertIsNone(se.find_ngspice())


if __name__ == "__main__":
    unittest.main()
