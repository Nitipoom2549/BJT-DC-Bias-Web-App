import unittest
import xml.etree.ElementTree as ET

from plots import NO_DATA_MESSAGE, ac_plot_svg, tran_plot_svg

SVG = "{http://www.w3.org/2000/svg}"


def polylines(svg: str) -> list[list[tuple[float, float]]]:
    root = ET.fromstring(svg)
    traces = []
    for element in root.iter(f"{SVG}polyline"):
        points = []
        for pair in element.attrib["points"].split():
            x_text, y_text = pair.split(",")
            points.append((float(x_text), float(y_text)))
        traces.append(points)
    return traces


class AcPlotTests(unittest.TestCase):
    def test_trace_uses_the_full_vertical_plot_area(self):
        points = [
            {"freq_hz": 10 ** (index / 10), "gain_db": index, "phase_deg": -180 + index * 10}
            for index in range(11)
        ]
        traces = polylines(ac_plot_svg(points))
        self.assertEqual(len(traces), 2)
        for trace in traces:
            ys = [y for _, y in trace]
            self.assertLess(min(ys), 100)
            self.assertGreater(max(ys), 200)
            self.assertTrue(all(52 <= y <= 248 for y in ys))

    def test_empty_data_shows_thai_no_data_message(self):
        self.assertIn(NO_DATA_MESSAGE, ac_plot_svg([]))


class TransientPlotTests(unittest.TestCase):
    def test_both_traces_use_the_full_vertical_plot_area(self):
        tran = {
            "time_ms": [0, 1, 2, 3, 4, 5],
            "vin_v": [0.0, 0.02, 0.0, -0.02, 0.0, 0.02],
            "vout_v": [0.0, -0.03, 0.0, 0.03, 0.0, -0.03],
        }
        traces = polylines(tran_plot_svg(tran))
        self.assertEqual(len(traces), 2)
        ys = [y for trace in traces for _, y in trace]
        self.assertLess(min(ys), 100)
        self.assertGreater(max(ys), 200)
        self.assertTrue(all(52 <= y <= 268 for y in ys))

    def test_empty_data_shows_thai_no_data_message(self):
        self.assertIn(NO_DATA_MESSAGE, tran_plot_svg({}))


if __name__ == "__main__":
    unittest.main()
