"""Return path detours per signal and comparison of two versions. Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import pcb_return_path as rp  # noqa: E402
import pcb_route_compare as compare  # noqa: E402
from pcb_geom import MM  # noqa: E402


def mm(*v):
    return [x * MM for x in v]


def line(net, a, b, layer=1):
    return {"id": f"{net}{a}{b}", "net": net, "layer": layer, "a": mm(*a), "b": mm(*b), "w": 10}


def rect(x0, y0, x1, y1):
    x0, y0, x1, y1 = mm(x0, y0, x1, y1)
    return [x0, y0, "L", x1, y0, x1, y1, x0, y1, x0, y0]


def board(cut=None, vias=(), lines=(), **kw):
    """40 × 40 mm, GND on both sides, the bottom with a rectangular cut (x0, y0, x1, y1) in it."""
    whole = rect(0, 0, 40, 40)
    return dict({"lines": list(lines), "pads": [], "outline": [[0, 0], mm(40, 40)],
                 "vias": [{"id": str(v), "net": "GND", "x": v[0] * MM, "y": v[1] * MM, "d": 24, "h": 12} for v in vias],
                 "pours": [{"id": "t", "net": "GND", "layer": 1, "lw": 8}, {"id": "b", "net": "GND", "layer": 2, "lw": 8}],
                 "fills": [{"pour": "t", "layer": 1, "path": whole},
                           {"pour": "b", "layer": 2, "path": [whole, rect(*cut)] if cut else whole}]}, **kw)


CK, DA = line("CK", (20, 5), (20, 35)), line("DA", (30, 5), (30, 35))
CUT = (10, 19.6, 30.5, 20.4)


class Detours(unittest.TestCase):
    def test_whole_plane_has_no_detour(self):
        self.assertEqual(rp.detours(board(lines=[CK]))["CK"], {"mm": 0.0, "spots": []})

    def test_around_the_cut(self):
        v = rp.detours(board(CUT, lines=[CK, DA]))
        self.assertAlmostEqual(v["CK"]["mm"], 19.5, delta=2)   # about 10 mm out and back
        self.assertLess(v["DA"]["mm"], 2)                      # crosses near the end of the cut
        self.assertAlmostEqual(v["CK"]["spots"][0][1][1], 20.5, delta=0.5)

    def test_vias_shorten_it_but_a_whole_plane_is_better(self):
        v = rp.detours(board(CUT, vias=[(19.2, 19), (19.2, 21)], lines=[CK]))["CK"]["mm"]
        self.assertLess(v, 6)
        self.assertGreater(v, 1)

    def test_bent_trace_and_supply(self):
        bent = [line("CK", (20, 5), (20, 20)), line("CK", (20, 20), (20, 35))]   # corner inside the cut
        self.assertGreater(rp.detours(board(CUT, lines=bent))["CK"]["mm"], 15)
        self.assertGreater(rp.detours(board(CUT, lines=[line("VLED", (20, 5), (20, 35))]))["VLED"]["mm"], 15)   # supplies count too

    def test_not_evaluated(self):
        self.assertIsNone(rp.detours(board(copperLayers=[{"id": 1}, {"id": 2}, {"id": 15}])))
        self.assertIsNone(rp.detours(dict(board(), fills=[])))


class Compare(unittest.TestCase):
    def test_total_better_but_one_net_worse(self):
        old = rp.detours(board(CUT, lines=[CK, DA]))
        new = rp.detours(board((25, 19.6, 35, 20.4), lines=[CK, DA]))   # the cut moved from CK to DA
        c = rp.compare(old, new)
        self.assertLess(c["signals"][1], c["signals"][0])
        self.assertEqual([r[0] for r in c["worse"]], ["DA"])
        self.assertEqual([r[0] for r in c["better"]], ["CK"])

    def test_supply_made_worse_is_listed(self):
        sup = line("VLED", (30, 5), (30, 35))
        c = rp.compare(rp.detours(board(CUT, lines=[CK, sup])), rp.detours(board((25, 19.6, 35, 20.4), lines=[CK, sup])))
        self.assertEqual([r[0] for r in c["worse"]], ["VLED"])
        self.assertGreater(c["supplies"][1], c["supplies"][0])

    def test_in_route_compare(self):
        a, b = board(CUT, lines=[CK, DA]), board((25, 19.6, 35, 20.4), lines=[CK, DA])
        self.assertIn("| DA |", compare.report(a, b, "a", "b").split("Return path per net")[1].split("## ")[0])


if __name__ == "__main__":
    unittest.main()
