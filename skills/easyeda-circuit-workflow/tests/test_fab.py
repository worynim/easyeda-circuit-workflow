"""Tests for export_fab.py file checks (no EasyEDA). Run: python3 -m unittest discover -s tests"""
import io
import os
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import export_fab as fab  # noqa: E402

G = b"%FSLAX45Y45*%\nX0Y0D02*\nM02*\n"
BASE = {"Gerber_TopLayer.GTL": G, "Gerber_BottomLayer.GBL": G, "Gerber_TopSolderMaskLayer.GTS": G,
        "Gerber_BottomSolderMaskLayer.GBS": G, "Gerber_BoardOutlineLayer.GKO": G, "Gerber_TopSilkscreenLayer.GTO": G,
        "Drill_PTH_Through.DRL": b"M48\nT01C0.3\nM30\n"}


def zipped(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


def table(rows, enc="utf-16"):
    return "\n".join("\t".join(r) for r in rows).encode(enc)


class Gerber(unittest.TestCase):
    def test_complete_two_layer(self):
        names, found, problems, warnings = fab.check_gerber_zip(zipped(BASE), copper=2)
        self.assertEqual(problems, [])
        self.assertIn("top silk", found)

    def test_missing_outline_and_drill(self):
        z = {k: v for k, v in BASE.items() if "Outline" not in k and "Drill" not in k}
        problems = fab.check_gerber_zip(zipped(z))[2]
        self.assertTrue(any("outline" in p for p in problems))
        self.assertTrue(any("drill" in p for p in problems))

    def test_inner_layer_count(self):
        z = dict(BASE, **{"Gerber_InnerLayer1.G1": G})
        self.assertTrue(fab.check_gerber_zip(zipped(z), copper=4)[2])            # 1 inner file, expected 2
        z["Gerber_InnerLayer2.G2"] = G
        self.assertFalse(fab.check_gerber_zip(zipped(z), copper=4)[2])
        p, w = fab.check_gerber_zip(zipped(BASE), copper=4, copper_sure=False)[2:]
        self.assertFalse(p)
        self.assertTrue(w)

    def test_truncated_and_empty(self):
        z = dict(BASE, **{"Gerber_TopLayer.GTL": b"%FSLAX45Y45*%\nX0Y0D02*\n", "Gerber_BottomLayer.GBL": b""})
        problems = fab.check_gerber_zip(zipped(z))[2]
        self.assertTrue(any("M02" in p for p in problems))
        self.assertTrue(any("empty" in p for p in problems))

    def test_not_zip(self):
        self.assertTrue(fab.check_gerber_zip(b"nope")[2])


class Parts(unittest.TestCase):
    BOM = table([["ID", "Name", "Designator", "Quantity"], ["1", "10k", "R1,R2", "2"], ["2", "ESP32", "U1", "1"]])
    PNP = table([["Designator", "Footprint", "Mid X", "Mid Y", "Layer", "Rotation"],
                 ["R1", "0402", "1", "1", "T", "0"], ["R2", "0402", "2", "1", "T", "0"], ["U1", "QFN", "5", "5", "T", "90"]])

    def test_designators(self):
        self.assertEqual(fab.table_designators(self.BOM), ["R1", "R2", "U1"])
        self.assertEqual(fab.table_designators(self.PNP), ["R1", "R2", "U1"])
        self.assertEqual(fab.table_designators(table([["Designator"], ["C1 C2"]], "utf-8")), ["C1", "C2"])

    def test_match(self):
        files = {"gerber": zipped(BASE), "bom": self.BOM, "pnp": self.PNP}
        problems, details = fab.check_files(files, {"copper": 2, "parts": ["R1", "R2", "U1"]})
        self.assertEqual(problems, [])
        self.assertEqual(details["counts"]["bom_designators"], 3)

    def test_mismatch_and_missing_file(self):
        files = {"gerber": zipped(BASE), "bom": self.BOM, "pnp": None}
        problems, _ = fab.check_files(files, {"parts": ["R1", "R2", "U1", "J1"]})
        self.assertTrue(any("pnp: generation failed" in p for p in problems))
        problems = fab.compare_parts(["R1", "R2", "U1"], ["R1", "U1", "U1"], ["R1", "R2", "U1", "J1"])
        self.assertTrue(any("J1" in p and "not BOM" in p for p in problems))
        self.assertTrue(any("R2" in p and "pick-and-place" in p for p in problems))
        self.assertTrue(any("more than once" in p for p in problems))

    def test_manifest(self):
        m = fab.manifest({"project": "P", "pcb": "B", "copper": 2}, {"bom": ("x/a.csv", b"abc")}, {}, [], "v1")
        self.assertEqual(m["files"][0]["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual((m["pcb"], m["revision"]), ("B", "v1"))


if __name__ == "__main__":
    unittest.main()
