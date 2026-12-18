"""Tests for the maintainer tools. Run: python3 -m unittest discover -s tools/tests"""
import os
import json
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import package_skill as pkg  # noqa: E402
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


class Package(unittest.TestCase):
    def test_package_layout_and_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            path, meta = pkg.package(t)
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                self.assertIn("easyeda-circuit-workflow/SKILL.md", names)
                self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])
                info = json.loads(z.read("easyeda-circuit-workflow/PACKAGE.json"))
            self.assertEqual(set(info["files"]), set(pkg.files()))
            self.assertEqual(pkg.compare(path), {"changed": [], "missing": [], "extra": []})

    def test_install_backs_up_and_compare_finds_drift(self):
        with tempfile.TemporaryDirectory() as t:
            skills = os.path.join(t, "skills")
            dest, backup = pkg.install(skills)
            self.assertIsNone(backup)
            self.assertEqual(pkg.compare(dest), {"changed": [], "missing": [], "extra": []})
            with open(os.path.join(dest, "SKILL.md"), "a") as f:
                f.write("\nlocal edit\n")
            os.remove(os.path.join(dest, "references", "bring-up.md"))
            open(os.path.join(dest, "notes.txt"), "w").close()
            d = pkg.compare(dest)
            self.assertEqual((d["changed"], d["missing"], d["extra"]), (["SKILL.md"], ["references/bring-up.md"], ["notes.txt"]))
            dest2, backup = pkg.install(skills)
            self.assertTrue(os.path.exists(os.path.join(backup, "notes.txt")))
            self.assertEqual(pkg.compare(dest2)["changed"], [])

    def test_version_from_changelog(self):
        self.assertRegex(pkg.version(), r"^\d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
