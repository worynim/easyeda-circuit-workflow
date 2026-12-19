"""Tests for the built-in CLI backend of eda_exec.py and for sch_netlist_diff.py (without EasyEDA).
Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import eda_exec  # noqa: E402
import sch_netlist_diff as nd  # noqa: E402


def done(stdout):
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")


class CliBackend(unittest.TestCase):
    def setUp(self):
        env = {"EASYEDA_CLI": "/x/easyeda-pro", "EASYEDA_SESSION": "S1", "EASYEDA_BACKEND": "auto"}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_success_is_bridge_shape(self):
        with mock.patch("subprocess.run", return_value=done('{"ok":true,"value":{"a":1},"logs":[]}\n')) as run:
            r = eda_exec.execute("return {a: 1};", timeout=10)
        self.assertEqual(r, {"success": True, "result": {"a": 1}})
        args = run.call_args[0][0]
        self.assertEqual(args[:4], ["/x/easyeda-pro", "invoke", "--session", "S1"])
        self.assertIn("--code-file", args)
        self.assertEqual(run.call_args[1]["input"], "return {a: 1};")

    def test_error_and_stderr_line(self):
        out = '{"ok":false,"error":{"code":"EXECUTION_ERROR","message":"boom"}}\nEXECUTION_ERROR: boom\n'
        with mock.patch("subprocess.run", return_value=done(out)):
            r = eda_exec.execute("throw new Error('boom')")
        self.assertFalse(r["success"])
        self.assertEqual(r["error"], "EXECUTION_ERROR: boom")

    def test_bridge_forced(self):
        with mock.patch.dict(os.environ, {"EASYEDA_BACKEND": "bridge"}):
            self.assertFalse(eda_exec.use_cli())

    def test_session_pick(self):
        rows = [{"sessionId": "A", "status": "alive"}, {"sessionId": "B", "status": "closed"}]
        listing = done(json.dumps({"ok": True, "value": rows}))
        with mock.patch.dict(os.environ, {"EASYEDA_SESSION": ""}), mock.patch("subprocess.run", return_value=listing):
            self.assertEqual(eda_exec.pick_session(), "A")
        rows.append({"sessionId": "C", "status": "alive"})
        listing = done(json.dumps({"ok": True, "value": rows}))
        with mock.patch.dict(os.environ, {"EASYEDA_SESSION": ""}), mock.patch("subprocess.run", return_value=listing):
            with self.assertRaises(SystemExit):
                eda_exec.pick_session()


def netlist(conns):
    """conns: {designator: {pin: net}} -> minimal JLCEDA netlist."""
    comps = {}
    for des, pins in conns.items():
        comps[des] = {"props": {"Designator": des},
                      "pinInfoMap": {p: {"number": p, "net": n} for p, n in pins.items()}}
    return {"components": comps}


class NetlistDiff(unittest.TestCase):
    BEFORE = {"U1": {"1": "3V3", "2": "GND", "5": "$1N10"}, "R1": {"1": "3V3", "2": "$1N10"}, "C1": {"1": "3V3", "2": "GND"}}

    def test_no_change(self):
        r = nd.diff(netlist(self.BEFORE), netlist(self.BEFORE))
        self.assertEqual(r["changed"], [])

    def test_auto_rename_is_not_a_change(self):
        after = json.loads(json.dumps(self.BEFORE).replace("$1N10", "$1N99"))
        r = nd.diff(netlist(self.BEFORE), netlist(after))
        self.assertEqual(r["changed"], [])
        self.assertEqual(r["renamed"], [("$1N10", "$1N99")])

    def test_moved_pin_and_new_part(self):
        after = json.loads(json.dumps(self.BEFORE))
        after["U1"]["5"] = "LED_A"
        after["R2"] = {"1": "LED_A", "2": "GND"}
        r = nd.diff(netlist(self.BEFORE), netlist(after))
        pins = {p: (b, a) for p, b, a in r["changed"]}
        self.assertEqual(pins["U1.5"], ("$1N10", "LED_A"))
        self.assertEqual(pins["R2.2"], ("", "GND"))
        self.assertNotIn("C1.2", pins)            # GND only gained R2.2; old members are unchanged
        self.assertNotIn("R1.2", pins)            # U1.5's old neighbour stays where it was
        self.assertEqual(r["parts_added"], ["R2"])
        self.assertTrue(nd.is_expected("R2.1", {"R2"}))
        self.assertFalse(nd.is_expected("R1.2", {"U1.5", "R2"}))

    def test_merge_reports_smaller_net(self):
        after = json.loads(json.dumps(self.BEFORE).replace("$1N10", "3V3"))
        r = nd.diff(netlist(self.BEFORE), netlist(after))
        self.assertEqual([p for p, _, _ in r["changed"]], ["R1.2", "U1.5"])


if __name__ == "__main__":
    unittest.main()
