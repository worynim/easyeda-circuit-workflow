"""Unit tests that run without EasyEDA. Only the scripts' pure functions are tested.

Run: python3 -m unittest discover -s tests   (from the skill folder)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import design_calc as calc  # noqa: E402
import easyeda_to_spice as spice  # noqa: E402
import pcb_ratsnest as rat  # noqa: E402
import pcb_route_check as route  # noqa: E402
import pcb_snap  # noqa: E402
import sch_layout_check as layout  # noqa: E402
import sch_snap  # noqa: E402
import sync_check  # noqa: E402
import trace_width  # noqa: E402


class SpiceValue(unittest.TestCase):
    def test_plain(self):
        for v, want in [("330Ω", "330"), ("4.7kΩ", "4.7k"), ("100nF", "100n"), ("10uH", "10u"),
                        ("1M", "1meg"), ("1m", "1m"), ("10k", "10k"), ("470R", "470")]:
            self.assertEqual(spice.spice_value(v), want, v)

    def test_rkm(self):
        for v, want in [("4K7", "4.7k"), ("4k7", "4.7k"), ("1R5", "1.5"), ("2M2", "2.2meg"), ("4n7", "4.7n")]:
            self.assertEqual(spice.spice_value(v), want, v)

    def test_bad(self):
        with self.assertRaises(ValueError):
            spice.spice_value("NC")


class SnapJs(unittest.TestCase):
    def test_layers_shown_then_restored(self):
        js = pcb_snap.build_js([1, 3, 11, 12])
        self.assertIn("setLayerVisible([1, 3, 11, 12], true)", js)  # only the given layers are shown, the rest hidden
        self.assertIn("finally { await eda.pcb_Layer.setLayerVisible(); }", js)  # all layers restored even on failure

    def test_no_layers(self):
        self.assertNotIn("setLayerVisible", pcb_snap.build_js([]))

    def test_sch_region(self):
        js = sch_snap.build_js([0, 100, 200, 0], open_sch=True)
        self.assertIn("openDocument", js)
        self.assertIn("zoomToRegion(0,200,100,0)", js)


class Ground(unittest.TestCase):
    def test_names(self):
        for n in ("GND", "AGND", "PGND", "VSS", "VSSA", "vss"):
            self.assertTrue(layout.is_ground(n), n)
        for n in ("+5V", "VCC", "VDD", "3V3", ""):
            self.assertFalse(layout.is_ground(n), n)


def line(i, net, a, b, layer=1, w=10):
    return {"id": i, "net": net, "layer": layer, "a": list(a), "b": list(b), "w": w}


def pad(des, n, net, x, y, layer=1, shape=("RECT", 40, 40)):
    return {"des": des, "n": n, "net": net, "x": x, "y": y, "layer": layer, "pad": list(shape)}


class RouteCheck(unittest.TestCase):
    def test_clean_45(self):
        d = {"lines": [line("1", "N", (0, 0), (100, 0)), line("2", "N", (100, 0), (200, 100))],
             "vias": [], "pads": [pad("R1", 1, "N", 0, 0), pad("R2", 1, "N", 200, 100, layer=12)]}
        self.assertFalse(any(route.check(d).values()))

    def test_right_angle_and_bad_angle(self):
        d = {"lines": [line("1", "N", (0, 0), (100, 0)), line("2", "N", (100, 0), (100, 100)),
                       line("3", "M", (0, 300), (100, 330))],
             "vias": [], "pads": [pad("R1", 1, "N", 0, 0), pad("R2", 1, "N", 100, 100),
                                  pad("R3", 1, "M", 0, 300), pad("R4", 1, "M", 100, 330)]}
        issues = route.check(d)
        self.assertEqual(len(issues["E"]), 1)
        self.assertEqual(len(issues["A"]), 1)

    def test_dangling_end_and_via(self):
        d = {"lines": [line("1", "N", (0, 0), (100, 0))],
             "vias": [{"id": "v", "net": "S", "x": 500, "y": 500, "d": 24}],
             "pads": [pad("R1", 1, "N", 0, 0)]}
        issues = route.check(d)
        self.assertEqual(len(issues["B"]), 1)
        self.assertEqual(len(issues["D"]), 1)

    def test_smd_rect_45_entry(self):
        d = {"lines": [line("1", "N", (0, 0), (100, 100))], "vias": [],
             "pads": [pad("R1", 1, "N", 0, 0), pad("J1", 1, "N", 100, 100, layer=12)]}
        self.assertEqual(len(route.check(d)["F"]), 1)  # only the SMD is flagged; through-hole (12) is an exception

    def test_floating_copper(self):
        sq = lambda x, y: [x, y, "L", x + 100, y, x + 100, y + 100, x, y + 100]  # noqa: E731
        d = {"lines": [], "pads": [pad("U1", 1, "GND", 20, 20, layer=2)],
             "vias": [{"id": "v1", "net": "GND", "x": 50, "y": 50, "d": 24},
                      {"id": "v2", "net": "GND", "x": 520, "y": 520, "d": 24}],
             "pours": [{"id": "p", "net": "GND", "layer": 2, "keepIslands": False}],
             "fills": [{"pour": "p", "layer": 2, "path": sq(0, 0)},        # pad + 2 vias: pass
                       {"pour": "p", "layer": 2, "path": sq(500, 500)},    # 1 via: one point
                       {"pour": "p", "layer": 2, "path": [sq(1000, 0), sq(1040, 40)]}]}  # island with a hole
        k = route.check(d)["K"]
        self.assertEqual(len(k), 2)
        self.assertIn("one point", k[0])
        self.assertIn("island", k[1])

    def test_pour_keep_islands(self):
        d = {"lines": [], "pads": [], "vias": [],
             "pours": [{"id": "p", "net": "GND", "layer": 2, "keepIslands": True}], "fills": []}
        self.assertEqual(len(route.check(d)["K"]), 1)


def comp(des, uid, pins):
    return {"props": {"Designator": des, "Unique ID": uid},
            "pinInfoMap": {str(i): {"number": n, "net": net} for i, (n, net) in enumerate(pins)}}


class SyncCheck(unittest.TestCase):
    def test_same(self):
        sch = {"components": {"a": comp("R1", "u1", [("1", "A"), ("2", "B")])}}
        pcb = [{"des": "R1", "uid": "u1", "pins": [["1", "A"], ["2", "B"]]}]
        out = sync_check.compare(sch, pcb)
        self.assertFalse(any(out.values()))

    def test_renamed_and_missing(self):
        sch = {"components": {"a": comp("R1", "u1", [("1", "VIN"), ("2", "B")]), "b": comp("C1", "u2", [("1", "B")])}}
        pcb = [{"des": "R1", "uid": "u1", "pins": [["1", "$1N5"], ["2", "B"]]}]
        out = sync_check.compare(sch, pcb)
        self.assertEqual(out["missing_on_pcb"], ["C1"])
        self.assertEqual(out["renamed_nets"], [{"sch": "VIN", "pcb": "$1N5"}])


class TraceWidth(unittest.TestCase):
    def test_reference_widths(self):
        # pcb-rules.md reference values: 1 A ≈ 0.30 mm, 3 A ≈ 1.37 mm (outer 1 oz, ΔT 10 °C)
        self.assertAlmostEqual(trace_width.ipc2221_width_mm(1.0), 0.30, delta=0.02)
        self.assertAlmostEqual(trace_width.ipc2221_width_mm(3.0), 1.37, delta=0.05)

    def test_floor(self):
        self.assertEqual(trace_width.design_width_mm(0.001, kind="signal")[-1], 0.25)
        self.assertEqual(trace_width.design_width_mm(0.001, kind="power")[-1], 0.4)

    def test_resistance(self):
        # 1 oz copper ≈ 0.49 mΩ per square at 20 °C: 1 mm × 100 mm = 100 squares ≈ 49 mΩ
        self.assertAlmostEqual(trace_width.trace_resistance_ohm(1.0, 100.0), 0.0491, delta=0.001)
        self.assertGreater(trace_width.trace_resistance_ohm(1.0, 100.0, temp_c=60), trace_width.trace_resistance_ohm(1.0, 100.0))
        self.assertAlmostEqual(trace_width.trace_resistance_ohm(1.0, 100.0, oz=2.0), 0.0246, delta=0.001)

    def test_drop_width_round_trip(self):
        w = trace_width.drop_width_mm(2.0, 80.0, 0.05, temp_c=35)
        self.assertAlmostEqual(trace_width.trace_resistance_ohm(w, 80.0, temp_c=35) * 2.0, 0.05, places=6)
        # long, modest current: the drop limit is wider than the IPC heating width
        self.assertGreater(trace_width.drop_width_mm(0.5, 300, 0.05), trace_width.ipc2221_width_mm(0.5))

    def test_vias(self):
        i, r = trace_width.via_capacity()                  # 0.3 mm hole, 18 µm, 1.6 mm, ΔT 10
        self.assertAlmostEqual(i, 1.48, delta=0.05)
        self.assertAlmostEqual(r * 1000, 1.53, delta=0.1)
        self.assertEqual(trace_width.vias_needed(4.0), 3)
        self.assertEqual(trace_width.vias_needed(0.1), 1)


class Ratsnest(unittest.TestCase):
    def test_cross_and_touch(self):
        self.assertTrue(rat.segments_cross(((0, 0), (10, 10)), ((0, 10), (10, 0))))
        self.assertFalse(rat.segments_cross(((0, 0), (10, 0)), ((0, 5), (10, 5))))     # parallel
        self.assertFalse(rat.segments_cross(((0, 0), (10, 0)), ((10, 0), (10, 10))))   # touching end

    def test_facing_pins_same_order_vs_reversed(self):
        # two rows of 4 pins: same order -> 0 crossings, reversed order -> 4*3/2 = 6
        same = {f"N{i}": ((i * 50, 0), (i * 50, 100)) for i in range(4)}
        rev = {f"N{i}": ((i * 50, 0), ((3 - i) * 50, 100)) for i in range(4)}
        self.assertEqual(len(rat.crossings(same)), 0)
        self.assertEqual(len(rat.crossings(rev)), 6)

    def test_two_pin_nets_by_unique_id(self):
        nets = {("u1", "1"): "SIG", ("u2", "1"): "SIG", ("u1", "2"): "5V", ("u2", "2"): "GND",
                ("u1", "3"): "BUS", ("u2", "3"): "BUS", ("u3", "1"): "BUS"}
        pads = [("u1", "OLD1", "1", 0, 0), ("u2", "OLD2", "1", 0, 100), ("u1", "OLD1", "2", 50, 0),
                ("u2", "OLD2", "2", 50, 100), ("u1", "OLD1", "3", 9, 0), ("u2", "OLD2", "3", 9, 9), ("u3", "X", "1", 1, 1)]
        self.assertEqual(rat.two_pin_nets(pads, nets), {"SIG": [(0, 0), (0, 100)]})   # power and 3-pin nets left out
        self.assertEqual(rat.summarize({"SIG": ((0, 0), (0, 393.7))}, [])["length_mm"], 10.0)

    def test_power_names(self):
        for n in ("GND", "5V", "3V3", "+12V", "VBUS", "VCC_IO"):
            self.assertTrue(rat.is_power(n), n)
        for n in ("M1_A", "SR_CLK", "SDA", "EXP_IO5"):
            self.assertFalse(rat.is_power(n), n)


class DesignCalc(unittest.TestCase):
    def test_num(self):
        for t, want in [("10k", 1e4), ("4k7", 4700), ("2M2", 2.2e6), ("500k", 5e5), ("4.7u", 4.7e-6), ("1.5", 1.5)]:
            self.assertAlmostEqual(calc.num(t), want, msg=t)

    def test_crystal(self):
        self.assertAlmostEqual(calc.crystal_caps(12, 3), 18.0)

    def test_ldo(self):
        p = calc.ldo_power(5, 3.3, 0.3)
        self.assertAlmostEqual(p, 0.51)
        self.assertAlmostEqual(calc.junction_temp(40, p, 100), 91.0)

    def test_divider_led(self):
        vout, i, _, _ = calc.divider(4.2, 100e3, 100e3)
        self.assertAlmostEqual(vout, 2.1)
        self.assertAlmostEqual(i, 21e-6)
        r, _ = calc.led_resistor(3.3, 2.0, 0.005)
        self.assertAlmostEqual(r, 260.0)

    def test_buck(self):
        duty, di, l, ipk = calc.buck_inductor(12, 5, 1, 500e3)
        self.assertAlmostEqual(duty, 5 / 12)
        self.assertAlmostEqual(l, 7 * (5 / 12) / (500e3 * 0.3))
        self.assertAlmostEqual(ipk, 1.15)

    def test_derate_exit(self):
        self.assertEqual(calc.main(["derate", "--kind", "cap-voltage", "--actual", "5", "--rated", "10"]), 0)
        self.assertEqual(calc.main(["derate", "--kind", "cap-voltage", "--actual", "5", "--rated", "6.3"]), 1)


if __name__ == "__main__":
    unittest.main()
