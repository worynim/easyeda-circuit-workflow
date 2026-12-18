"""Tests for pcb_route_apply.py change planning (no EasyEDA). Run: python3 -m unittest discover -s tests"""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import pcb_plan_route as plan  # noqa: E402
import pcb_route_apply as apply  # noqa: E402


def line(i, net, a, b, layer=1, w=10):
    return {"id": i, "net": net, "layer": layer, "a": list(a), "b": list(b), "w": w}


def via(i, net, x, y):
    return {"id": i, "net": net, "x": x, "y": y, "d": 24, "h": 12}


def dump(lines=(), vias=(), layers=(1, 2)):
    return {"lines": list(lines), "vias": list(vias), "pads": [], "copperLayers": [{"id": x} for x in layers]}


ROUTE = {"tracks": [{"net": "A", "layer": 1, "a": [0, 0], "b": [100, 0], "w": 10},
                    {"net": "B", "layer": 2, "a": [0, 50], "b": [100, 50], "w": 10}],
         "vias": [{"net": "A", "x": 100, "y": 0, "d": 24, "h": 12}, {"net": "GND", "x": 200, "y": 200, "d": 24, "h": 12}],
         "fails": []}


class PlanChanges(unittest.TestCase):
    def test_replace_all_erases_outer_and_net_vias_only(self):
        d = dump([line("l1", "A", (0, 0), (100, 0)), line("l2", "C", (0, 90), (50, 90), layer=2)],
                 [via("v1", "A", 100, 0), via("v2", "", 300, 300)])
        ch = apply.plan_changes(ROUTE, d, "replace-all")
        self.assertEqual(ch["erase_lines"], ["l1", "l2"])
        self.assertEqual(ch["erase_vias"], ["v1"])          # mounting hole (no net) stays
        self.assertEqual(ch["erase_layers"], [1, 2])
        self.assertEqual(ch["not_in_plan"], 1)               # l2 (net C) is not in the plan
        self.assertEqual(ch["not_in_plan_nets"], ["C"])
        self.assertFalse(ch["errors"])

    def test_add_only_erases_nothing(self):
        d = dump([line("l1", "A", (0, 0), (100, 0))], [via("v1", "A", 100, 0)])
        ch = apply.plan_changes(ROUTE, d, "add-only")
        self.assertEqual((ch["erase_lines"], ch["erase_vias"]), ([], []))
        self.assertEqual(len(ch["create_tracks"]), 2)

    def test_nets_limits_erase_and_create(self):
        d = dump([line("l1", "A", (0, 0), (100, 0)), line("l2", "B", (0, 50), (100, 50), layer=2)],
                 [via("v1", "A", 100, 0), via("v3", "GND", 10, 10)])
        ch = apply.plan_changes(ROUTE, d, "nets", {"A"})
        self.assertEqual(ch["erase_lines"], ["l1"])
        self.assertEqual(ch["erase_vias"], ["v1"])           # the user's GND via is untouched
        self.assertEqual([t["net"] for t in ch["create_tracks"]], ["A"])
        self.assertEqual([v["net"] for v in ch["create_vias"]], ["A"])
        self.assertEqual(ch["skipped"], 2)                   # B track and GND stitching via

    def test_inner_traces_outside_plan_stop_the_apply(self):
        d = dump([line("l1", "A", (0, 0), (100, 0)), line("i1", "A", (100, 0), (100, 300), layer=16)],
                 [via("v1", "A", 100, 0)], layers=(1, 2, 15, 16))
        ch = apply.plan_changes(ROUTE, d, "replace-all")
        self.assertTrue(any("inner2 A" in e for e in ch["errors"]))
        ch = apply.plan_changes(ROUTE, d, "replace-all", extra_layers=[16])
        self.assertFalse(ch["errors"])
        self.assertIn("i1", ch["erase_lines"])
        self.assertEqual(ch["erase_layers"], [1, 2, 16])

    def test_inner_layer_in_plan_is_erased_too(self):
        r = dict(ROUTE, tracks=ROUTE["tracks"] + [{"net": "A", "layer": 16, "a": [100, 0], "b": [100, 300], "w": 10}])
        d = dump([line("i1", "A", (100, 0), (100, 300), layer=16)], layers=(1, 2, 15, 16))
        ch = apply.plan_changes(r, d, "replace-all")
        self.assertEqual(ch["erase_layers"], [1, 2, 16])
        self.assertEqual(ch["erase_lines"], ["i1"])
        self.assertEqual(ch["not_in_plan"], 0)

    def test_inner_traces_of_other_nets_do_not_block_nets_mode(self):
        d = dump([line("i1", "B", (0, 0), (0, 300), layer=16)], layers=(1, 2, 15, 16))
        self.assertFalse(apply.plan_changes(ROUTE, d, "nets", {"A"})["errors"])

    def test_layer_the_board_lacks(self):
        r = dict(ROUTE, tracks=[{"net": "A", "layer": 16, "a": [0, 0], "b": [9, 0], "w": 10}])
        self.assertTrue(apply.plan_changes(r, dump(), "replace-all")["errors"])
        r = dict(ROUTE, tracks=[{"net": "A", "layer": 3, "a": [0, 0], "b": [9, 0], "w": 10}])
        self.assertTrue(any("non-copper" in e for e in apply.plan_changes(r, dump(), "add-only")["errors"]))

    def test_restore_erases_every_copper_layer(self):
        d = dump([line("l1", "A", (0, 0), (9, 0)), line("i1", "B", (0, 0), (0, 9), layer=15)], [via("v1", "A", 9, 0)],
                 layers=(1, 2, 15, 16))
        back = {"tracks": [{"net": "A", "layer": 1, "a": [0, 0], "b": [9, 0], "w": 10}], "vias": []}
        ch = apply.plan_changes(back, d, "restore")
        self.assertEqual(sorted(ch["erase_lines"]), ["i1", "l1"])
        self.assertFalse(ch["errors"])

    def test_preview_shows_names_and_warning(self):
        d = dump([line("l2", "C", (0, 90), (50, 90))])
        txt = apply.preview_text(apply.plan_changes(ROUTE, d, "replace-all"), {"project": "P1", "pcb": "Main"})
        self.assertIn("P1", txt)
        self.assertIn("Main", txt)
        self.assertIn("WARNING", txt)


class ApplyJs(unittest.TestCase):
    def test_erase_by_id(self):
        js = apply.erase_js({"erase_lines": ["l1"], "erase_vias": ["v1"]})
        self.assertIn('["l1"]', js)
        self.assertNotIn("filter", js)

    def test_create_reports_new_via_ids(self):
        js = apply.create_js({"create_tracks": ROUTE["tracks"], "create_vias": ROUTE["vias"]})
        self.assertIn("before.has", js)
        self.assertEqual(js.count("pcb_PrimitiveVia.create"), 2)

    def test_refresh_moves_only_given_ids(self):
        js = apply.refresh_js(["v9"])
        self.assertIn('["v9"]', js)
        self.assertIn("ids.has", js)
        self.assertIn("bad.push", js)              # reads x back

    def test_backup_files(self):
        with tempfile.TemporaryDirectory() as t:
            ch = apply.plan_changes(ROUTE, dump(), "replace-all")
            apply.save_backup(os.path.join(t, "b"), {"info": {"pcb": "X"}, "dump": dump()}, ROUTE, ch, "preview")
            self.assertEqual(sorted(os.listdir(os.path.join(t, "b"))), ["dump.json", "preview.txt", "route_out.json", "summary.json"])
            with open(os.path.join(t, "b", "summary.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["info"]["pcb"], "X")


class MainFlow(unittest.TestCase):
    """main() with the bridge replaced: which calls run in each mode."""

    def run_main(self, args, fail_stage=None):
        calls = []
        state = {"info": {"project": "P", "pcb": "B"},
                 "dump": dump([line("l1", "A", (0, 0), (100, 0))], [via("v1", "A", 100, 0)])}

        def fake(js, timeout=120):
            stage = ("read" if "__dump" in js else "erase" if "pcb_PrimitiveLine.delete" in js else
                     "create" if "PrimitiveLine.create" in js else "refresh" if "modify" in js else "save")
            calls.append(stage)
            if stage == fail_stage:
                return {"success": False, "error": "boom"}
            return {"success": True, "result": {"read": state, "erase": {"lines": 1, "vias": 1},
                                                "create": {"n": 4, "newVias": ["n1", "n2"]},
                                                "refresh": {"moved": 2, "bad": []}, "save": True}[stage]}
        with tempfile.TemporaryDirectory() as t:
            rp = os.path.join(t, "route_out.json")
            with open(rp, "w", encoding="utf-8") as f:
                json.dump(ROUTE, f)
            out, code = StringIO(), 0
            with mock.patch("eda_exec.execute", fake), mock.patch.object(sys, "argv", ["x", rp] + args), redirect_stdout(out):
                try:
                    apply.main()
                except SystemExit as e:
                    code = e.code
            backups = os.listdir(os.path.join(t, "route_backups")) if os.path.isdir(os.path.join(t, "route_backups")) else []
        return calls, code, out.getvalue(), backups

    def test_dry_run_and_no_mode_change_nothing(self):
        for args in (["--replace-all", "--dry-run"], []):
            calls, code, out, backups = self.run_main(args)
            self.assertEqual(calls, ["read"])
            self.assertEqual(backups, [])

    def test_replace_all_runs_every_stage_with_backup(self):
        calls, code, out, backups = self.run_main(["--replace-all"])
        self.assertEqual(calls, ["read", "erase", "create", "refresh", "save"])
        self.assertEqual(len(backups), 1)
        self.assertIn("Refreshed 2 new vias", out)

    def test_add_only_skips_erase(self):
        self.assertEqual(self.run_main(["--add-only"])[0], ["read", "create", "refresh", "save"])

    def test_failure_names_stage_and_restore(self):
        calls, code, out, backups = self.run_main(["--replace-all"], fail_stage="create")
        self.assertIn("create", str(code))
        self.assertIn("--restore", str(code))
        self.assertNotIn("refresh", calls)


class PlanLayers(unittest.TestCase):
    def test_layer_issues(self):
        p = {"routes": [{"net": "A", "layer": 16, "points": []}, {"net": "B", "layer": 5, "points": []}]}
        out = plan.layer_issues(p, dump(layers=(1, 2)))
        self.assertEqual(len(out), 2)
        self.assertFalse(plan.layer_issues({"routes": [{"net": "A", "layer": 16}]}, dump(layers=(1, 2, 15, 16))))


if __name__ == "__main__":
    unittest.main()
