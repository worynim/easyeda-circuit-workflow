"""Unit tests for high-speed/differential pair checks (without EasyEDA). Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import pcb_hs_check as hs  # noqa: E402
import pcb_route_check as route  # noqa: E402
from pcb_geom import MM  # noqa: E402

PROF = hs.PROFILES["usb2"]


def line(i, net, a, b, layer=1, w=8):
    return {"id": i, "net": net, "layer": layer, "a": list(a), "b": list(b), "w": w}


def board(extra_lines=(), vias=(), fills=None, pads=()):
    """4-layer board: 2000×1000 mil, USB_DP/USB_DN pair on L1 (gap 8 mil, center 16 mil), L2 (15) is a GND fill."""
    lines = [line("p1", "USB_DP", (200, 500), (1800, 500)), line("n1", "USB_DN", (200, 516), (1800, 516))]
    lines += list(extra_lines)
    return {"lines": lines, "vias": list(vias), "pads": list(pads), "outline": [[0, 0], [2000, 1000]],
            "copperLayers": [{"id": 1, "type": "SIGNAL"}, {"id": 15, "type": "SIGNAL"},
                             {"id": 16, "type": "SIGNAL"}, {"id": 2, "type": "SIGNAL"}],
            "pours": [{"id": "g", "net": "GND", "layer": 15}],
            "fills": fills if fills is not None else [{"pour": "g", "layer": 15, "path": ["R", 0, 1000, 2000, 1000]}],
            "diffPairs": [{"name": "USB", "p": "USB_DP", "n": "USB_DN"}]}


def run(d, se=(), **opts):
    a = type("A", (), {"pairs": None, "auto_pairs": False})()
    return hs.check(d, hs.collect_pairs(d, a), list(se), PROF, opts)


class HighSpeed(unittest.TestCase):
    def test_auto_pairs(self):
        got = hs.auto_pairs({"USB_DP", "USB_DN", "ETH_TX_P", "ETH_TX_N", "GND", "TEMP"})
        self.assertIn(("USB", "USB_DP", "USB_DN"), got)
        self.assertIn(("ETH_TX", "ETH_TX_P", "ETH_TX_N"), got)
        self.assertEqual(len(got), 2)

    def test_good_pair(self):
        issues, skipped, rep = run(board())
        for k in "ABCDEFGH":
            self.assertEqual(issues[k], [], k)
        self.assertEqual(rep["pairs"][0]["coupled_pct"], 100.0)

    def test_skew(self):
        d = board([line("n2", "USB_DN", (1800, 516), (1800, 600))])   # only N is 84 mil (2.1 mm) longer
        issues, _, _ = run(d)
        self.assertTrue(issues["A"])

    def test_reference_gap(self):
        # GND fill broken at x 900–1100 → pair crosses the gap
        fills = [{"pour": "g", "layer": 15, "path": ["R", 0, 1000, 900, 1000]},
                 {"pour": "g", "layer": 15, "path": ["R", 1100, 1000, 900, 1000]}]
        issues, _, _ = run(board(fills=fills))
        self.assertEqual(len(issues["D"]), 2)

    def test_plane_layer_not_evaluated(self):
        d = board(fills=[])
        d["copperLayers"][1]["type"] = "PLANE"
        issues, skipped, _ = run(d)
        self.assertEqual(issues["D"], [])
        self.assertTrue(skipped.get("D"))

    def test_return_via_and_via_count(self):
        v = [{"net": "USB_DP", "x": 1000, "y": 500, "d": 24}]
        issues, _, _ = run(board(vias=v))
        self.assertTrue(issues["B"])     # P 1 / N 0
        self.assertTrue(issues["E"])     # no GND via
        v += [{"net": "USB_DN", "x": 1000, "y": 516, "d": 24}, {"net": "GND", "x": 1000, "y": 560, "d": 24}]
        issues, _, _ = run(board(vias=v))
        self.assertEqual(issues["B"], [])
        self.assertEqual(issues["E"], [])

    def test_clearance_and_clock(self):
        other = line("o", "LED", (200, 545), (1800, 545))   # 21 mil (0.53 mm) from the DN edge
        issues, _, _ = run(board([other]))
        self.assertTrue(issues["F"])
        far = line("c", "MCLK", (200, 560), (1800, 560))     # 36 mil (0.91 mm): passes for an ordinary net, fails for a clock
        self.assertEqual(run(board([far]))[0]["F"], [])
        self.assertTrue(run(board([far]), clock="CLK")[0]["F"])

    def test_stub_and_edge(self):
        stub = line("s", "USB_DP", (1000, 500), (1000, 300))   # T-branch from the middle of the pair
        issues, _, _ = run(board([stub]))
        self.assertTrue(issues["G"])
        edge = board()
        edge["lines"][0]["a"] = [40, 500]
        edge["lines"][1]["a"] = [40, 516]
        self.assertTrue(run(edge)[0]["H"])

    def test_route_check_inner_layers(self):
        d = {"lines": [line("1", "SIG", (0, 0), (100, 0), layer=1), line("2", "SIG", (0, 0), (0, 100), layer=15)],
             "vias": [], "pads": []}
        lay = route.layer_summary(d)
        self.assertEqual(lay["inner_mm"], {"L15": round(100 / MM, 1)})
        self.assertEqual(lay["gnd_side"], "bottom")


if __name__ == "__main__":
    unittest.main()
