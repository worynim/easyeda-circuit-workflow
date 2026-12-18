"""Tests for the maintainer tools. Run: python3 -m unittest discover -s tools/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import rule_index  # noqa: E402


class RuleIndex(unittest.TestCase):
    def test_index_is_current_and_ids_do_not_collide(self):
        text, problems = rule_index.build()
        self.assertEqual(problems, [])
        with open(rule_index.OUT, encoding="utf-8") as f:
            self.assertEqual(f.read(), text, "run python3 tools/rule_index.py")

    def test_every_rule_listed_once(self):
        rs, dup = rule_index.rules()
        self.assertEqual(dup, [])
        text, _ = rule_index.build()
        for r in rs:
            self.assertEqual(text.count(f"\n| {r} |"), 1, r)

    def test_check_ids_have_prefix(self):
        for cid in rule_index.checks():
            self.assertRegex(cid, r"^(RC|HS|PL|SL)-")


if __name__ == "__main__":
    unittest.main()
