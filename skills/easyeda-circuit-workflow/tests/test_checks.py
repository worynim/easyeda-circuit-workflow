"""Unit tests for newer checks and tools (without EasyEDA). Run: python3 -m unittest discover -s tests"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import bom_audit  # noqa: E402
import eda_exec  # noqa: E402
import pcb_plan_route as plan  # noqa: E402
import pcb_route_check as route  # noqa: E402
import pcb_route_compare as compare  # noqa: E402
import pcb_silk_place as silk  # noqa: E402
import sch_layout_check as layout  # noqa: E402
from pcb_geom import MM, Pad  # noqa: E402


def line(i, net, a, b, layer=1, w=10):
    return {"id": i, "net": net, "layer": layer, "a": list(a), "b": list(b), "w": w}


def pad(des, n, net, x, y, layer=1, shape=("RECT", 40, 20, 0), rot=0):
    return {"des": des, "n": n, "net": net, "x": x, "y": y, "layer": layer, "pad": list(shape), "rot": rot}


class PadGeometry(unittest.TestCase):
    def test_rotated_rect(self):
        p = Pad(0, 0, ["RECT", 40, 20, 0], rot=90)   # rotated, so the pad is tall
        self.assertTrue(p.contains((0, 19)))
        self.assertFalse(p.contains((19, 0)))
        self.assertAlmostEqual(p.edge_dist((0, 30)), 10, places=6)

    def test_45deg_rect(self):
        p = Pad(0, 0, ["RECT", 40, 20, 0], rot=45)
        self.assertTrue(p.contains((14, 14)))       # along the long axis
        self.assertFalse(p.contains((-14, 14)))     # along the short axis, only up to 10 mil
        self.assertTrue(p.axis_aligned((0, 0), (10, 10)))
        self.assertFalse(p.axis_aligned((0, 0), (10, 0)))

    def test_oval_and_circle(self):
        o = Pad(0, 0, ["OVAL", 60, 20])
        self.assertTrue(o.contains((29, 0)))
        self.assertFalse(o.contains((29, 9)))
        c = Pad(0, 0, ["ELLIPSE", 20, 20])
        self.assertAlmostEqual(c.edge_dist((20, 0)), 10)

    def test_bbox_rotation(self):
        for got, want in zip(Pad(0, 0, ["RECT", 40, 20, 0], rot=90).bbox(), (-10, -20, 10, 20)):
            self.assertAlmostEqual(got, want)


class RouteRules(unittest.TestCase):
    def test_rotated_pad_entry(self):
        # entering a 90°-rotated SMD square pad vertically is along its axis, so not F
        d = {"lines": [line("1", "N", (0, 0), (0, 100)), line("2", "N", (0, 100), (0, 300))], "vias": [],
             "pads": [pad("R1", 1, "N", 0, 0, rot=90), pad("R2", 1, "N", 0, 300, layer=12, shape=("ELLIPSE", 60, 60))]}
        self.assertEqual(route.check(d)["F"], [])

    def test_smd_exit_short(self):
        # goes straight only 10 mil from the pad edge, then bends 45° → G
        d = {"lines": [line("1", "N", (0, 0), (30, 0)), line("2", "N", (30, 0), (130, 100))], "vias": [],
             "pads": [pad("R1", 1, "N", 0, 0), pad("J1", 1, "N", 130, 100, layer=12, shape=("ELLIPSE", 60, 60))]}
        self.assertEqual(len(route.check(d)["G"]), 1)

    def test_smd_exit_long_ok(self):
        d = {"lines": [line("1", "N", (0, 0), (80, 0)), line("2", "N", (80, 0), (180, 100))], "vias": [],
             "pads": [pad("R1", 1, "N", 0, 0), pad("J1", 1, "N", 180, 100, layer=12, shape=("ELLIPSE", 60, 60))]}
        self.assertEqual(route.check(d)["G"], [])

    def test_clearance_and_via_pad(self):
        d = {"lines": [line("1", "A", (0, 0), (200, 0)), line("2", "B", (0, 14), (200, 14))],
             "vias": [{"id": "v", "net": "A", "x": 300, "y": 0, "d": 24}],
             "pads": [pad("R1", 1, "A", 0, 0), pad("R1", 2, "A", 200, 0), pad("R2", 1, "B", 0, 14, shape=("RECT", 4, 4, 0)),
                      pad("R2", 2, "B", 200, 14, shape=("RECT", 4, 4, 0)), pad("C1", 1, "C", 320, 0)]}
        issues = route.check(d)
        self.assertTrue(any("2" in s for s in issues["H"]))    # trace gap 14-10 = 4 mil < 0.2 mm
        self.assertEqual(len(issues["I"]), 1)                 # via touches the C1 pad

    def test_edge(self):
        d = {"lines": [line("1", "N", (5, 50), (5, 150))], "vias": [], "pads": [
            pad("R1", 1, "N", 5, 50, layer=12, shape=("ELLIPSE", 20, 20)), pad("R2", 1, "N", 5, 150, layer=12, shape=("ELLIPSE", 20, 20))],
            "board": [0, 0, 500, 500]}
        self.assertEqual(len(route.check(d)["J"]), 1)
        d.pop("board")
        self.assertEqual(route.check(d)["J"], [])

    def test_t_branch_acute(self):
        th = ("ELLIPSE", 30, 30)
        d = {"lines": [line("1", "N", (0, 0), (200, 0)), line("2", "N", (100, 0), (200, 100))], "vias": [],
             "pads": [pad("A", 1, "N", 0, 0, 12, th), pad("B", 1, "N", 200, 0, 12, th), pad("C", 1, "N", 200, 100, 12, th)]}
        self.assertTrue(any("T-branch" in s for s in route.check(d)["E"]))

    def test_layer_summary(self):
        d = {"lines": [line("1", "S", (0, 0), (MM * 10, 0), layer=1), line("2", "S", (0, 0), (MM * 2, 0), layer=2),
                       line("3", "GND", (0, 0), (MM * 50, 0), layer=2)], "vias": [], "pads": []}
        s = route.layer_summary(d)
        self.assertEqual((s["gnd_side"], s["opposite_side_copper_mm"]), ("bottom", 2.0))

    def test_k_fill_units_and_tht_ring(self):
        # fill path in 10-mil units; THT pad and via centers sit in clearance holes, the piece reaches only their edge
        th = ("ELLIPSE", 60, 60)
        hole = ["R", 10, 90, 80, 80]  # x 100..900, y 100..900 mil after ×10, with a void around each part below
        d = {"outline": [[0, 0], [1000, 1000]], "lines": [], "pads": [pad("J1", 1, "GND", 125, 500, 12, th)],
             "vias": [{"id": "v", "net": "GND", "x": 875, "y": 500, "d": 24}],
             "pours": [{"id": "p", "net": "GND", "layer": 2}], "fills": [{"pour": "p", "layer": 2, "path": hole}]}
        self.assertEqual(route.check(d)["K"], [])

    def test_smd_exit_t_split_ok(self):
        # exit stub from an SMD pad ends on a trunk that EasyEDA split into two collinear pieces at the junction
        d = {"lines": [line("s", "N", (0, 0), (0, -20)), line("t1", "N", (-200, -20), (0, -20)),
                       line("t2", "N", (0, -20), (200, -20))], "vias": [],
             "pads": [pad("U", 1, "N", 0, 0, 1, ("RECT", 20, 20, 0)), pad("A", 1, "N", -200, -20, 12, ("ELLIPSE", 30, 30)),
                      pad("B", 1, "N", 200, -20, 12, ("ELLIPSE", 30, 30))]}
        self.assertEqual(route.check(d)["G"], [])


class PlanRoute(unittest.TestCase):
    def dump(self):
        th = ("ELLIPSE", 60, 60)
        return {"pads": [pad("J1", 1, "N", 100, 100, 12, th), pad("J2", 1, "N", 900, 100, 12, th)], "lines": [], "vias": []}

    def test_clean_plan(self):
        p = {"board": [0, 0, 1000, 1000], "routes": [{"net": "N", "layer": 1, "width_mm": 0.25, "points": [[100, 100], [900, 100]]}]}
        out = plan.plan_route(p, self.dump())
        self.assertEqual(out["fails"], [])
        self.assertEqual(len(out["tracks"]), 1)

    def test_keepout_and_stitch(self):
        p = {"board": [0, 0, 1000, 1000], "keepouts": [{"name": "body", "layers": [1], "box": [400, 50, 600, 150]}],
             "routes": [{"net": "N", "layer": 1, "width_mm": 0.25, "points": [[100, 100], [900, 100]]}],
             "stitch": {"net": "GND", "near_vias": False, "along_mm": 0, "grid_mm": 6}}
        out = plan.plan_route(p, self.dump())
        self.assertTrue(any(f.startswith("PL-K ") for f in out["fails"]))
        self.assertGreater(out["stitch_count"], 0)
        self.assertTrue(all(v["net"] == "GND" for v in out["vias"]))

    def test_stitch_hole_gap_same_net(self):
        # same-net THT pad: a stitching via must keep drill-to-drill distance, not just touch the pad
        d = {"pads": [dict(pad("H", 1, "GND", 500, 500, 12, ("ELLIPSE", 66, 66)), hole=40)], "lines": [], "vias": []}
        p = {"board": [0, 0, 1000, 1000], "routes": [], "stitch": {"net": "GND", "near_vias": False, "along_mm": 0, "grid_mm": 2}}
        out = plan.plan_route(p, d)
        hv = plan.RULES["via_hole_mm"] * MM
        gap = min(math.dist((v["x"], v["y"]), (500, 500)) for v in out["vias"]) - 20 - hv / 2
        self.assertGreaterEqual(gap, plan.RULES["hole_gap_mm"] * MM - 0.01)


class RouteCompare(unittest.TestCase):
    def test_w16_numbers(self):
        # baseline: a signal on the bottom (GND side) with a via pair; new: same signal moved to the top
        A = {"lines": [line("1", "S", (0, 0), (MM * 20, 0), layer=2), line("2", "S", (0, 0), (MM * 30, 0), layer=1)],
             "vias": [{"id": "v", "net": "S", "x": 0, "y": 0}], "pads": []}
        B = {"lines": [line("1", "S", (0, 0), (MM * 50, 0), layer=1)], "vias": [], "pads": [],
             "copperFills": [{"id": "f", "net": "5V", "layer": 1, "bbox": [0, 0, MM * 4, MM * 7]}]}
        md = compare.report(A, B, "a", "b")
        self.assertIn("| bottom 20.0 | bottom 0.0 |", md)
        self.assertIn("| 1 / 1 | 0 / 0 |", md)
        self.assertIn("5V L1 4.0×7.0 mm", md)


class SilkPlace(unittest.TestCase):
    def test_right_first_and_avoid_silk(self):
        class Mask:
            def __init__(self, boxes):
                self.boxes = boxes

            def hit(self, b):
                return any(silk.overlap(b, o, 0) for o in self.boxes)

        prep = {"comps": {"R1": {"layer": 1, "bbox": [100, 100, 160, 130], "attr": "a1"},
                          "R2": {"layer": 1, "bbox": [400, 100, 460, 130], "attr": "a2"}},
                "size": {"R1": [50, 40], "R2": [50, 40]}}
        board = [0, 0, 1000, 1000]
        items, fails = silk.place(prep, {}, board, {3: [], 4: []}, {3: Mask([(470, 80, 560, 150)])})
        by = {i["text"]: i for i in items}
        self.assertEqual(fails, [])
        self.assertGreater(by["R1"]["x"], 160)   # right
        self.assertLess(by["R2"]["y"], 100)      # right is blocked by silk, so below-right


class Bom(unittest.TestCase):
    def netlist(self):
        def c(des, lcsc, cls="", bom="yes"):
            return {"props": {"Designator": des, "Supplier Part": lcsc, "JLCPCB Part Class": cls, "Add into BOM": bom,
                              "Manufacturer Part": "X"}}
        return {"components": {"1": c("R1", "C25804", "Basic Part"), "2": c("R2", "C25804", "Basic Part"),
                               "3": c("U1", "C9900012345", "Extended Part"), "4": c("D1", "C123", "Extended Part"),
                               "5": c("J1", ""), "6": c("H1", "", bom="no")}}

    def test_offline(self):
        lines, summ, problems = bom_audit.audit(bom_audit.bom_lines(self.netlist()))
        self.assertEqual(summ["lines"], 4)
        self.assertEqual((summ["basic"], summ["extended"], summ["loading_fee_usd"]), (1, 1, 3.0))
        self.assertEqual(len(problems), 2)   # C99 user number, no number

    def test_live_and_sides(self):
        live = {"C25804": {"stock": 1000, "price": 0.001, "tier": "Basic"}, "C123": {"stock": 0, "price": None, "tier": "Extended"}}
        sides = {"R1": {"layer": 1, "smd": True}, "D1": {"layer": 2, "smd": True}, "J1": {"layer": 2, "smd": False}}
        _, summ, problems = bom_audit.audit(bom_audit.bom_lines(self.netlist()), live, sides)
        self.assertFalse(summ["single_side"])
        self.assertTrue(any("stock 0" in p for p in problems))


class Lifecycle(unittest.TestCase):
    def lines(self):
        return [{"lcsc": "C1", "designators": ["U1"], "mfr_part": "SENSOR-1", "qty": 4, "stock": 30},
                {"lcsc": "C2", "designators": ["R1", "R2"], "mfr_part": "RES", "qty": 2, "stock": 30}]

    def run_with(self, **rec):
        day = bom_audit.datetime.date(2026, 6, 1)
        base = {"status": "active", "source": "https://example.com", "checked": "2026-05-01"}
        return bom_audit.lifecycle_problems(self.lines(), {"SENSOR-1": dict(base, **rec)}, day)

    def test_records(self):
        self.assertEqual(self.run_with(), [])
        self.assertIn("eol", self.run_with(status="EOL")[0])
        self.assertEqual(self.run_with(status="eol", accepted="one-off board, 30 bought"), [])
        self.assertIn("not a pass", self.run_with(status="unknown")[0])
        self.assertIn("days old", self.run_with(checked="2025-01-01")[0])
        self.assertIn("no date", self.run_with(checked=None)[0])
        self.assertIn("no source", self.run_with(source="")[0])

    def test_missing_record_and_plain_parts(self):
        p = bom_audit.lifecycle_problems(self.lines(), {})
        self.assertEqual(len(p), 1)            # U1 only: resistors need no record
        self.assertIn("not checked", p[0])

    def test_supply_for_the_order(self):
        self.assertEqual(bom_audit.supply_problems(self.lines(), 2), [])
        self.assertEqual(len(bom_audit.supply_problems(self.lines(), 5)), 1)   # 20 needed, 30 in stock


class Sheets(unittest.TestCase):
    def test_title_block_a4(self):
        self.assertEqual(layout.title_block({"minX": 0, "minY": 0, "maxX": 1170, "maxY": 827}), (458, 15, 1160, 191))

    def test_title_block_moves_with_sheet(self):
        tb = layout.title_block({"minX": 0, "minY": 0, "maxX": 1654, "maxY": 1170})   # A3
        self.assertEqual(tb[2], 1644)

    def test_page_selector(self):
        self.assertIn("const __i = 0;", eda_exec.open_sch_js())
        self.assertIn("const __i = 2;", eda_exec.open_sch_js("3"))
        self.assertIn('p.name === "Power"', eda_exec.open_sch_js("Power"))
        self.assertIn("getAllPcbsInfo", eda_exec.open_pcb_js(2))


if __name__ == "__main__":
    unittest.main()
