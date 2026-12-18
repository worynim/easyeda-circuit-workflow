"""Tests for pcb_drc_rules.py (no EasyEDA). Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import pcb_drc_rules as rules  # noqa: E402


def cfg(clear=8, track=6, hole=12, dia=24, edge=12):
    return {"name": "JLCPCB", "config": {
        "Safe Clearance": {"General": {"ruleState": 1, "ticket": 99, "trackToTrack": clear, "padToPad": clear + 2}},
        "Track": {"General": {"minWidth": track, "defaultWidth": 10, "maxWidth": 100}},
        "Via Size": {"General": {"viaDiameterMin": dia, "viaHoleMin": hole}},
        "Other Clearance": {"General": {"boardOutlineClearance": edge}},
        "Differential Pair": {"USB": {"gap": 2}}},
        "netRules": [], "netByNetRules": [], "regionRules": [], "netClasses": [],
        "diffPairs": []}


class Rules(unittest.TestCase):
    def state(self, r):
        return {row["kind"]: row["state"] for row in r["rows"]}

    def test_all_pass(self):
        r = rules.audit(cfg())                              # 8 mil = 0.203 mm, 12/24 mil via ≈ 0.30/0.61 mm
        self.assertEqual(set(self.state(r).values()), {"PASS"})

    def test_warn_below_target_fail_below_fab(self):
        s = self.state(rules.audit(cfg(clear=6, edge=6)))      # 0.15 mm: above fab 0.10, below target 0.2
        self.assertEqual((s["clearance"], s["edge"]), ("WARN", "FAIL"))   # edge 0.152 < fab 0.2
        self.assertEqual(self.state(rules.audit(cfg(track=3)))["track"], "FAIL")
        self.assertEqual(self.state(rules.audit(cfg(track=3), layers=4))["track"], "FAIL")
        self.assertEqual(self.state(rules.audit(cfg(track=3.6), layers=4))["track"], "PASS")

    def test_ignores_gap_ticket_default_and_max(self):
        r = rules.audit(cfg())
        row = {x["kind"]: x for x in r["rows"]}
        self.assertNotIn("ticket", row["clearance"]["where"])
        self.assertIn("minWidth", row["track"]["where"])

    def test_not_evaluated_is_not_pass(self):
        r = rules.audit({"name": "x", "config": {"error": "TypeError"}})
        self.assertEqual(set(self.state(r).values()), {"NOT EVALUATED"})
        self.assertTrue(r["errors"])

    def test_mm_unit_and_strings(self):
        d = cfg()
        d["config"] = {"unit": "mm", "Safe Clearance": {"General": {"clearance": "0.2"}},
                       "Track": {"General": {"minWidth": 0.15}}, "Via": {"hole": 0.3, "diameter": 0.6},
                       "edge clearance": 0.3}
        self.assertEqual(set(self.state(rules.audit(d)).values()), {"PASS"})
        self.assertEqual(rules.flatten({"a": "0.2mm"}), [("a", 0.2, "mm")])
        d["config"]["unit"] = "mil"                                   # explicit unit on the value wins
        d["config"]["Safe Clearance"]["General"]["clearance"] = "0.2mm"
        self.assertEqual(self.state(rules.audit(d))["clearance"], "PASS")

    def test_diff_pair_without_rule(self):
        d = cfg()
        d["diffPairs"] = [{"name": "USB", "positiveNet": "USB_DP", "negativeNet": "USB_DN"}]
        self.assertTrue(rules.audit(d)["warnings"])
        d["netClasses"] = [{"name": "USB90", "nets": ["USB_DP", "USB_DN"]}]
        self.assertFalse(rules.audit(d)["warnings"])


if __name__ == "__main__":
    unittest.main()
