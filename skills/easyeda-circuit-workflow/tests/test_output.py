"""Output stays short (token budget): capped lists, cut eda_exec results, saved full lists. No EasyEDA needed."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import eda_exec  # noqa: E402
import outcap  # noqa: E402
import pcb_route_check as route  # noqa: E402


class Cwd:
    def __enter__(self):
        self.old, self.tmp = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        return self.tmp.name

    def __exit__(self, *exc):
        os.chdir(self.old)
        self.tmp.cleanup()


class Outcap(unittest.TestCase):
    def test_print_items_cuts(self):
        out = io.StringIO()
        with redirect_stdout(out):
            cut = outcap.print_items(list(range(25)), 10)
        self.assertTrue(cut)
        self.assertEqual(out.getvalue().count("    - "), 10)
        self.assertIn("... and 15 more", out.getvalue())

    def test_print_items_all(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(outcap.print_items(list(range(25)), 0))
        self.assertEqual(out.getvalue().count("    - "), 25)

    def test_count_by(self):
        self.assertEqual(outcap.count_by(["a", "b", "a"], lambda x: x), [("a", 2), ("b", 1)])

    def test_save_full_default_path(self):
        with Cwd():
            p = outcap.save_full({"x": 1}, "t")
            self.assertEqual(p, os.path.join(".eda_out", "t.json"))
            with open(p) as f:
                self.assertEqual(json.load(f), {"x": 1})

    def test_save_image_shrinks(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        b = io.BytesIO()
        Image.new("RGB", (2560, 1600)).save(b, "PNG")
        with Cwd():
            msg = outcap.save_image(b.getvalue(), "review/x.png", 1280)
            self.assertIn("1280x800", msg)
            with Image.open("review/x.png") as im:
                self.assertEqual(im.size, (1280, 800))
            outcap.save_image(b.getvalue(), "review/y.png", 0)
            with Image.open("review/y.png") as im:
                self.assertEqual(im.size, (2560, 1600))


class EdaExecOutput(unittest.TestCase):
    def run_main(self, argv, result):
        out = io.StringIO()
        with mock.patch("eda_exec.execute", lambda code: result), redirect_stdout(out):
            eda_exec.main(argv)
        return out.getvalue()

    def test_short_result_compact(self):
        with Cwd():
            text = self.run_main(["return 1;"], {"success": True, "result": [1, 2]})
            self.assertEqual(text.strip(), '{"success":true,"result":[1,2]}')
            self.assertFalse(os.path.exists(".eda_out"))

    def test_long_result_cut_and_saved(self):
        big = {"success": True, "result": [{"designator": f"R{i}", "x": i, "y": i} for i in range(500)]}
        with Cwd():
            text = self.run_main(["return all;"], big)
            self.assertLess(len(text), 3400)
            self.assertIn("cut at 3000", text)
            with open(".eda_out/eda_exec.json") as f:
                self.assertEqual(json.load(f), big)

    def test_full_flag(self):
        big = {"success": True, "result": list(range(3000))}
        with Cwd():
            text = self.run_main(["--full", "return all;"], big)
            self.assertNotIn("cut at", text)
            self.assertEqual(json.loads(text), big)


class RouteCheckOutput(unittest.TestCase):
    def dump(self, nets):
        lines, pads = [], []
        for i in range(nets):
            y = i * 200
            lines.append({"id": str(i), "net": f"N{i}", "layer": 1, "a": [0, y], "b": [100, y + 30], "w": 10})
            pads += [{"des": f"R{i}", "n": 1, "net": f"N{i}", "x": 0, "y": y, "layer": 1, "pad": ["RECT", 40, 40]},
                     {"des": f"R{i}", "n": 2, "net": f"N{i}", "x": 100, "y": y + 30, "layer": 1, "pad": ["RECT", 40, 40]}]
        return {"lines": lines, "vias": [], "pads": pads}

    def run_check(self, nets, *args):
        with Cwd() as d:
            p = os.path.join(d, "dump.json")
            with open(p, "w") as f:
                json.dump(self.dump(nets), f)
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["x", "--from", p] + list(args)), redirect_stdout(out):
                with self.assertRaises(SystemExit):
                    route.main()
            saved = os.path.exists(os.path.join(d, ".eda_out", "pcb_route_check.json"))
        return out.getvalue(), saved

    def test_many_nets_short_output(self):
        text, saved = self.run_check(40)
        self.assertIn("40 routed nets", text)
        self.assertIn("... and 30 more", text)   # RC-A: 40 off-angle traces, 10 shown
        self.assertTrue(saved)

    def test_net_table_and_full(self):
        text, saved = self.run_check(40, "--net-table", "--full")
        self.assertNotIn("routed nets (per-net", text)
        self.assertNotIn("more", text)
        self.assertFalse(saved)


if __name__ == "__main__":
    unittest.main()
