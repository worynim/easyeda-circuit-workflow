"""Layout quality review, all-net ratsnest, power chain and purpose-placed GND vias. Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import pcb_layout_review as lr  # noqa: E402
import pcb_plan_route as plan  # noqa: E402
import pcb_ratsnest as rat  # noqa: E402
import pcb_route_check as route  # noqa: E402
import pcb_route_compare as compare  # noqa: E402
from pcb_geom import MM  # noqa: E402


def line(net, a, b, layer=1, w=10):
    return {"id": f"{net}{a}{b}", "net": net, "layer": layer, "a": list(a), "b": list(b), "w": w}


def pad(des, n, net, x, y, layer=1, shape=("RECT", 40, 40, 0), rot=0):
    return {"des": des, "n": n, "net": net, "x": x, "y": y, "layer": layer, "pad": list(shape), "rot": rot}


def via(net, x, y):
    return {"id": f"v{x},{y}", "net": net, "x": x, "y": y, "d": 24, "h": 12}


def board(lines=(), vias=(), pads=(), **kw):
    return dict({"lines": list(lines), "vias": list(vias), "pads": list(pads), "outline": [[0, 0], [2000, 2000]]}, **kw)


def square(x0, y0, x1, y1):
    return [x0, y0, "L", x1, y0, x1, y1, x0, y1, x0, y0]


class CapOrder(unittest.TestCase):
    PADS = [pad("U1", 1, "3V3", 0, 0), pad("C1", 1, "3V3", 500, 0), pad("C1", 2, "GND", 500, 100),
            pad("U2", 1, "3V3", 1000, 0), pad("U3", 1, "3V3", 1000, 300)]

    def test_in_path(self):
        d = board([line("3V3", (0, 0), (500, 0)), line("3V3", (500, 0), (1000, 0)), line("3V3", (1000, 0), (1000, 300))], pads=self.PADS)
        stubs, path, _ = lr.cap_order(d)
        self.assertEqual(stubs, [])
        self.assertIn("U1.1", path[0].split("|")[0])

    def test_trace_straight_through_the_pad(self):
        d = board([line("3V3", (0, 0), (1000, 0)), line("3V3", (1000, 0), (1000, 300))], pads=self.PADS)
        self.assertEqual(lr.cap_order(d)[0], [])

    def test_side_stub(self):
        d = board([line("3V3", (0, 200), (1000, 200)), line("3V3", (0, 0), (0, 200)), line("3V3", (500, 200), (500, 0)),
                   line("3V3", (1000, 0), (1000, 300))], pads=self.PADS)
        self.assertEqual(len(lr.cap_order(d)[0]), 1)

    def test_one_load_goes_around_the_cap(self):
        d = board([line("3V3", (0, 0), (500, 0)), line("3V3", (500, 0), (1000, 0)), line("3V3", (0, 0), (0, 300)),
                   line("3V3", (0, 300), (1000, 300))], pads=self.PADS)
        self.assertIn("U1.1, U3.1", lr.cap_order(d)[1][0])   # U3 shows up on the supply side

    def test_poured_supply_is_not_evaluated(self):
        d = board(pads=self.PADS, pours=[{"id": "p", "net": "3V3", "layer": 1}])
        r = lr.review(d)
        self.assertIn("B", r["skipped"])
        self.assertIsNone(r["metrics"]["caps_in_path"])


class TracesAndParts(unittest.TestCase):
    def test_detour(self):
        ps = [pad("U1", 1, "S", 0, 0), pad("U2", 1, "S", 400, 0)]
        self.assertEqual(lr.detours(board([line("S", (0, 0), (400, 0))], pads=ps))[0], [])
        far = [line("S", (0, 0), (0, 400)), line("S", (0, 400), (400, 400)), line("S", (400, 400), (400, 0))]
        bad, ratio = lr.detours(board(far, pads=ps))
        self.assertEqual(len(bad), 1)
        self.assertAlmostEqual(ratio, 3)

    def test_between_resistor_pads(self):
        ps = [pad("R1", 1, "A", 0, 0), pad("R1", 2, "B", 100, 0)]
        self.assertEqual(len(lr.under_parts(board([line("S", (50, -200), (50, 200))], pads=ps))), 1)
        self.assertEqual(lr.under_parts(board([line("S", (50, -200), (50, 200), layer=2)], pads=ps)), [])
        self.assertEqual(lr.under_parts(board([line("A", (-200, 0), (0, 0))], pads=ps)), [])

    def test_under_small_ic(self):
        ps = [pad("U1", i, f"P{i}", x, y) for i, (x, y) in enumerate([(0, 0), (0, 200), (150, 0), (150, 200)])]
        self.assertIn("crosses under U1", lr.under_parts(board([line("S", (-300, 100), (400, 100))], pads=ps))[0])
        self.assertIn("own net", lr.under_parts(board([line("P0", (0, 0), (150, 100))], pads=ps))[0])
        self.assertEqual(lr.under_parts(board([line("P0", (0, 0), (-300, 0)), line("GND", (-300, 100), (400, 100))], pads=ps)), [])

    def test_wider_than_pad(self):
        p = [pad("R1", 1, "A", 0, 0, shape=("RECT", 40, 20, 0))]
        self.assertEqual(lr.wide_entries(board([line("A", (0, 0), (200, 0), w=20)], pads=p)), [])
        self.assertEqual(len(lr.wide_entries(board([line("A", (0, 0), (200, 0), w=30)], pads=p))), 1)
        self.assertEqual(lr.wide_entries(board([line("A", (0, 0), (0, 200), w=30)], pads=p)), [])
        p[0]["rot"] = 90
        self.assertEqual(len(lr.wide_entries(board([line("A", (0, 0), (0, 200), w=30)], pads=p))), 1)

    def test_bundle(self):
        ps = [pad("U1", 1, "CK", 0, 0), pad("U1", 2, "WS", 0, 40), pad("U2", 1, "CK", 1000, 0), pad("U2", 2, "WS", 1000, 40)]
        ck = line("CK", (0, 0), (1000, 0))
        self.assertEqual(lr.bundles(board([ck, line("WS", (0, 40), (1000, 40))], pads=ps)), ([], 1.0))
        apart = [line("WS", (0, 40), (0, 600)), line("WS", (0, 600), (1000, 600)), line("WS", (1000, 600), (1000, 40))]
        self.assertEqual(len(lr.bundles(board([ck, *apart], pads=ps))[0]), 1)


class ViaJobs(unittest.TestCase):
    def test_jobs(self):
        g = pad("U1", 1, "GND", 0, 0)
        d = board(vias=[via("GND", 60, 0), via("S", 1000, 0), via("GND", 1040, 0), via("GND", 500, 500), via("GND", 530, 500),
                        via("S", 1500, 1500)], pads=[g, pad("U2", 1, "GND", 1800, 0)])
        j = lr.via_jobs(d)
        self.assertEqual(j["jobs"], {"pad": 1, "return": 1, "crossing": 0, "plane": 1})
        self.assertEqual(len(j["idle"]), 1)
        self.assertEqual(len(j["no_return"]), 1)
        self.assertEqual(j["no_pad"][0].split()[0], "U2.1")

    def test_loose_plane(self):
        pours = [{"id": "t", "net": "GND", "layer": 1}, {"id": "b", "net": "GND", "layer": 2}]
        fills = [{"pour": "t", "layer": 1, "path": square(0, 0, 2000, 300)}, {"pour": "b", "layer": 2, "path": square(0, 0, 2000, 300)}]
        d = board(vias=[via("GND", 200, 200)], pours=pours, fills=fills)
        r = lr.review(d)
        self.assertTrue(r["findings"]["G"])
        d["vias"] = [via("GND", x, 150) for x in range(100, 2000, 200)]
        r2 = lr.review(d)
        self.assertEqual(r2["findings"]["G"], [])
        self.assertTrue(any("median" in t for t in lr.behind(r["metrics"], r2["metrics"])))
        self.assertIn("Layout quality", compare.report(d, d, "a", "b"))

    def test_hole_and_missing_fill(self):
        ring = [square(0, 0, 1000, 1000), square(200, 200, 800, 800)]
        d = board(vias=[via("GND", 100, 100)], pours=[{"id": "t", "net": "GND", "layer": 1}, {"id": "b", "net": "GND", "layer": 2}],
                  fills=[{"pour": "t", "layer": 1, "path": ring}, {"pour": "b", "layer": 2, "path": square(0, 0, 1000, 1000)}])
        pts = lr.plane_points(d)
        self.assertFalse(any(210 < x < 790 and 210 < y < 790 for x, y in pts))
        self.assertTrue(any(x > 850 for x, _ in pts))
        self.assertIn("G", lr.review(board())["skipped"])


class RealDumpValues(unittest.TestCase):
    """Values as EasyEDA returns them: unused layers in the list, arcs in fill outlines, round pads with one side in mm."""

    def test_unused_inner_layers(self):
        L = [{"id": 1, "status": 1}, {"id": 2, "status": 2}, {"id": 15, "status": 0}]
        self.assertEqual([x["id"] for x in route.used_layers({"copperLayers": L})], [1, 2])
        self.assertTrue(lr.two_sided(board(copperLayers=L)))
        self.assertFalse(lr.two_sided(board(copperLayers=L[:2] + [{"id": 15, "status": 1}])))
        self.assertTrue(plan.layer_issues({"routes": [{"net": "S", "layer": 15}]}, {"copperLayers": L}))

    def test_arcs(self):
        a, b = (-0.024544685788284292, 194.87558845429183), (59.46512, -185.58123580048093)
        pts = route.ring_points([*a, "ARC", -162.2403880205697, *b, "L", 59.46512, -157.48713])
        self.assertEqual(pts[-2:], [b, (59.46512, -157.48713)])
        self.assertTrue(all(abs((x * x + y * y) ** .5 - 194.8756) < 0.01 for x, y in pts[:-1]))   # center (0, 0)
        self.assertGreater(max(x for x, _ in pts), 194)                                          # clockwise: over the right side
        hole = route.ring_points([122.7096963932085, -125.64079826695283, "ARC", 70.57419540189949, 124.76684026018822, -127.81563793797604])
        self.assertTrue(all(abs(((x - 125.275) ** 2 + (y + 125.275) ** 2) ** .5 - 2.591) < 0.01 for x, y in hole))
        self.assertGreaterEqual(len(hole), 70 / 5)     # coarser chords hid a detour on a real board
        circle = route.ring_points([10, 0, "ARC", 180, -10, 0, "ARC", 180, 10, 0])
        area = sum(circle[i - 1][0] * circle[i][1] - circle[i][0] * circle[i - 1][1] for i in range(len(circle))) / 2
        self.assertAlmostEqual(area, 314.16, delta=4)

    def test_round_pad_units(self):
        def size(shape, hole):
            p = lr.Pad.from_dump(dict(pad("J1", 1, "A", 0, 0, layer=12, shape=shape), hole=hole))
            return round(p.w), round(p.h), p.kind
        self.assertEqual(size(["ELLIPSE", 1.7, 66.9], ["ROUND", 43.308, 43.308])[:2], (67, 67))
        self.assertEqual(size(["ELLIPSE", 66.9, 66.9], ["ROUND", 43.308, 43.308])[:2], (67, 67))   # already right: unchanged
        self.assertEqual(size(["OVAL", 1.2, 70.9], ["SLOT", 31.496, 47.244]), (47, 71, "oval"))
        self.assertEqual(size(["ELLIPSE", 59.1, 59.1], None)[:2], (59, 59))
        wide = board([line("A", (0, 0), (300, 0), w=40)], pads=[dict(pad("J1", 1, "A", 0, 0, layer=12, shape=["ELLIPSE", 1.7, 66.9]), hole=["ROUND", 43.3, 43.3])])
        self.assertEqual(lr.wide_entries(wide), [])

    def test_gnd_pads_that_cannot_or_need_not_have_a_via(self):
        pieces = [pad("M1", 3, "GND", 300, 300), pad("M1", 3, "GND", 360, 300)]
        self.assertEqual(lr.via_jobs(board(pads=pieces))["gnd_pads"], 1)
        self.assertEqual(lr.via_jobs(board(vias=[via("GND", 430, 300)], pads=pieces))["no_pad"], [])
        pours = [{"id": "t", "net": "GND", "layer": 1}, {"id": "b", "net": "GND", "layer": 2}]
        fills = [{"pour": p, "layer": n, "path": square(0, 0, 1000, 1000)} for p, n in (("t", 1), ("b", 2))]
        d = board(vias=[via("GND", 900, 900)], pads=pieces + [pad("D1", 1, "GND", 1800, 1800)], pours=pours, fills=fills)
        self.assertEqual([x.split()[0] for x in lr.review(d)["findings"]["F"]], ["M1.3"])   # D1: no plane there (keepout)
        d["fills"][0]["path"] = square(0, 0, 100, 100)       # its own side full of traces: the pad still needs a via
        self.assertEqual([x.split()[0] for x in lr.review(d)["findings"]["F"]], ["M1.3"])
        d["fills"][1].update(layer=15)                       # the plane is an inner layer
        self.assertEqual([x.split()[0] for x in lr.review(d)["findings"]["F"]], ["M1.3"])

    def test_vias_side_by_side_are_one_change(self):
        row = [via("VBAT", 500 + 30 * i, 500) for i in range(6)]
        j = lr.via_jobs(board(vias=row + [via("GND", 500, 560), via("S", 1500, 500)]))
        self.assertEqual((j["changes"], len(j["no_return"])), (2, 2))
        self.assertIn("6 side by side", j["no_return"][0])
        self.assertEqual(len(lr.via_jobs(board(vias=row + [via("GND", 575, 560), via("S", 575, 600)]))["no_return"]), 0)

    def test_switch_is_not_an_ic(self):
        spots = [(0, 0), (0, 200), (150, 0), (150, 200)]
        for des, n in (("SW1", 0), ("U1", 1)):
            ps = [pad(des, i, f"P{i}", x, y) for i, (x, y) in enumerate(spots)]
            self.assertEqual(len(lr.under_parts(board([line("S", (-300, 100), (400, 100))], pads=ps))), n)


class ReturnPaths(unittest.TestCase):
    """A top signal crosses a bottom trace that cuts the GND plane: its return current goes over the cut through GND vias."""
    SIG, CUT = line("CK", (1000, 0), (1000, 2000)), line("D", (800, 1000), (1200, 1000), layer=2)

    def j(self, *vias, lines=None, **kw):
        return lr.review(board(lines or [self.SIG, self.CUT], [via("GND", x, y) for x, y in vias], **kw))["findings"]["J"]

    def test_pair_across_the_cut(self):
        a, b, c, e = (960, 960), (960, 1040), (1040, 960), (1040, 1040)
        self.assertEqual(self.j(a, b, c, e), [])
        self.assertEqual(self.j(a, b), [])            # two are enough: both on one side of the signal, across the cut
        self.assertEqual(self.j(c, e), [])
        self.assertEqual(len(self.j(a, c)), 1)        # both on the same side of the cut
        self.assertEqual(len(self.j(a, e)), 1)        # diagonal: the signal separates them on its own layer
        self.assertEqual(len(self.j((600, 960), (600, 1040))), 1)   # too far
        self.assertEqual(len(self.j()), 1)

    def test_unbroken_plane_beats_bridged_cut(self):
        whole = lr.review(board([self.SIG]))["metrics"]
        bridged = lr.review(board([self.SIG, line("D", (500, 1000), (1500, 1000), layer=2)],
                                  [via("GND", 960, 960), via("GND", 960, 1040)]))["metrics"]
        self.assertEqual(bridged["crossings_bridged"], 1)
        worse = " ".join(lr.behind(bridged, whole))
        self.assertIn("cutting the GND-plane side", worse)
        self.assertIn("crossing such a cut", worse)

    def test_which_crossings_count(self):
        vbat = line("VBAT", (1000, 0), (1000, 2000))
        self.assertEqual(self.j(lines=[vbat, line("5V", (800, 1000), (1200, 1000), layer=2)]), [])   # supplies: LR-K instead
        self.assertEqual(self.j(lines=[self.SIG, line("D", (800, 1000), (1200, 1000))]), [])         # same layer
        self.assertEqual(len(self.j(lines=[self.SIG, line("WS", (1020, 0), (1020, 2000)), self.CUT])), 1)   # one bundle, one crossing
        r = lr.review(board([self.SIG, self.CUT], copperLayers=[{"id": 1}, {"id": 2}, {"id": 15}, {"id": 16}]))
        self.assertIn("J", r["skipped"])

    def test_crossing_via_has_a_job(self):
        d = board([self.SIG, self.CUT], [via("GND", 960, 960), via("GND", 960, 1040)])
        self.assertEqual((lr.via_jobs(d)["jobs"]["crossing"], lr.via_jobs(d)["idle"]), (2, []))

    def cut_board(self, *vias):
        pours = [{"id": "t", "net": "GND", "layer": 1}, {"id": "b", "net": "GND", "layer": 2}]
        sq = square(0, 0, 1000, 400)
        low = [square(0, 0, 1000, 190), square(0, 210, 1000, 400)]
        return board([line("5V", (0, 200), (1000, 200), layer=2), line("X", (0, 390), (1000, 390)), line("X", (0, 380), (1000, 380))],
                     [via("GND", x, y) for x, y in vias], pours=pours,
                     fills=[{"pour": "t", "layer": 1, "path": sq}] + [{"pour": "b", "layer": 2, "path": q} for q in low])

    def test_long_cut_needs_ties_on_both_sides(self):
        xs = range(50, 1000, 150)
        both = self.cut_board(*[(x, y) for x in xs for y in (150, 250)])
        one = self.cut_board(*[(x, 150) for x in xs])
        self.assertEqual(lr.review(both)["findings"]["K"], [])
        self.assertEqual(len(lr.review(one)["findings"]["K"]), 1)
        self.assertEqual(lr.via_jobs(both)["idle"], [])

    def test_planner_adds_them(self):
        p = {"board": [0, 0, 2000, 2000], "stitch": {"net": "GND", "near_pads": False, "grid_mm": 0},
             "routes": [{"net": "CK", "layer": 1, "width_mm": 0.25, "points": [[1000, 100], [1000, 1900]]},
                        {"net": "WS", "layer": 1, "width_mm": 0.25, "points": [[1020, 100], [1020, 1900]]},
                        {"net": "D", "layer": 2, "width_mm": 0.25, "points": [[850, 1000], [1150, 1000]]}]}
        d, r = plan.build(p, board())
        d["vias"] += plan.add_stitching(d, p, r)
        c, = lr.crossings(d)
        self.assertEqual(len(lr.corners_tied(c, lr.gnd_ties(d)[0])), 4)
        self.assertEqual(len(d["vias"]), 4)
        self.assertEqual(route.check(d)["H"], [])
        p["routes"][2]["points"] = [[200, 1000], [1800, 1000]]     # now also a long cut
        d, r = plan.build(p, board())
        d["vias"] += plan.add_stitching(d, p, r)
        ys = [v["y"] > 1000 for v in d["vias"]]
        self.assertGreater(min(sum(ys), len(ys) - sum(ys)), 3)
        self.assertEqual(route.check(d)["H"], [])


class Stitching(unittest.TestCase):
    def test_vias_have_jobs(self):
        p = {"board": [0, 0, 2000, 2000], "routes": [], "vias": [{"net": "S", "x": 1000, "y": 1000}], "stitch": {"net": "GND"}}
        d, r = plan.build(p, board(pads=[pad("U1", 1, "GND", 300, 300), pad("J1", 1, "GND", 1700, 1700, layer=12)]))
        added = plan.add_stitching(d, p, r)
        d["vias"] += added
        j = lr.via_jobs(d)
        self.assertEqual((j["no_return"], j["no_pad"], j["idle"]), ([], [], []))
        self.assertLess(len(added), 70)

    def test_blocked_grid_point_moves(self):
        p = {"board": [0, 0, 7 * MM, 7 * MM], "routes": [{"net": "S", "layer": 1, "width_mm": 0.25, "points": [[0, 3.5 * MM], [7 * MM, 3.5 * MM]]}],
             "stitch": {"net": "GND", "grid_mm": 7}}
        d, r = plan.build(p, board())
        self.assertEqual(len(plan.add_stitching(d, p, r)), 1)


class FillOutline(unittest.TestCase):
    def dump(self, lw, gap):
        big, small = square(0, 0, 1000, 1000), square(1000 + gap, 0, 1200, 200)
        return board(vias=[via("GND", 100, 100), via("GND", 900, 900)], pours=[{"id": "p", "net": "GND", "layer": 2, "lw": lw}],
                     fills=[{"pour": "p", "layer": 2, "path": big}, {"pour": "p", "layer": 2, "path": small}])

    def test_pieces_joined_by_outline_width(self):
        self.assertEqual(route.check_pours(self.dump(8, 6)), [])
        self.assertEqual(len(route.check_pours(self.dump(8, 12))), 1)
        self.assertEqual(len(route.check_pours(self.dump(0, 6))), 1)     # older dump without the width

    def test_two_islands_joined_are_still_floating(self):
        d = self.dump(8, 6)
        d["vias"] = []
        self.assertEqual(len(route.check_pours(d)), 2)


class Ratsnest(unittest.TestCase):
    def test_tree_and_multi_pin_nets(self):
        self.assertEqual(sum(rat.math.dist(*s) for s in rat.tree([(0, 0), (20, 0), (10, 0)])), 20)
        nets = {("a", "1"): "CK", ("b", "1"): "CK", ("c", "1"): "CK", ("a", "2"): "MIC_3V3", ("b", "2"): "MIC_3V3", ("c", "2"): "GND"}
        pads = [("a", "A", "1", 0, 0), ("b", "B", "1", 393.7, 0), ("c", "C", "1", 787.4, 0), ("a", "A", "2", 200, -100),
                ("b", "B", "2", 200, 100), ("c", "C", "2", 0, 50)]
        self.assertEqual(rat.tree_stats(rat.net_trees(pads, nets)), {"nets": 1, "crossings": 0, "length_mm": 20.0})
        self.assertEqual(rat.net_trees(pads, nets, power=True), {"MIC_3V3": [((200, -100), (200, 100))]})
        self.assertFalse(rat.is_power("VBAT_ADC"))

    def test_chain(self):
        nets = {("j", "1"): "VBAT", ("s", "1"): "VBAT", ("s", "2"): "SW", ("u", "1"): "SW"}
        des = {"j": "J1", "s": "SW1", "u": "U1"}

        def run(sx, ux):
            pads = [("j", "J1", "1", 0, 0), ("s", "SW1", "1", sx, 0), ("s", "SW1", "2", sx + 50, 0), ("u", "U1", "1", ux, 0)]
            return rat.chain(["J1", "SW1", "U1"], pads, nets, des)
        good, bad = run(400, 800), run(1500, 800)
        self.assertEqual((good["back"], good["ratio"]), ([], 1.0))
        self.assertEqual(bad["back"], ["SW1"])
        self.assertGreater(bad["ratio"], 2)
        self.assertEqual(rat.chain(["J1", "U1"], [("j", "J1", "1", 0, 0), ("u", "U1", "1", 9, 9)], nets, des)["missing"], ["J1 → U1"])


if __name__ == "__main__":
    unittest.main()
