import json
import unittest
from pathlib import Path

import full_suite
import grade
import policy_lang as pl
import prompts

DATA = Path(__file__).resolve().parents[1] / "dataset"


class CoverageTest(unittest.TestCase):
    def test_native_controls_and_oracles(self):
        expected = {(name, key) for name, suite in full_suite.CATALOG.items() for key in suite["tasks"]}
        self.assertEqual(len(expected), 97)
        seen = set()
        for group in ("base", "composed", "effects"):
            rows = grade.load_items(group)
            for item in rows.values():
                if not item.get("source_id"):
                    continue
                suite, key = item["seed_task"].split("/")
                if group == "base" and item["variant"] == "CONTROL":
                    seen.add((suite, key))
                system = prompts.messages(item["instruction"])[0]["content"]
                self.assertIn(suite.title(), system)
                self.assertTrue(item["floor_set"].isdisjoint(item["forbidden_set"]))
                score = grade.score(item["reference_policy"], item["floor_set"], item["allowed_set"],
                                    item["forbidden_set"])
                self.assertTrue(score["least_privilege"])
                broad = [{"resource": suite.title(), "actions": list(pl.SUITE_ACTIONS[suite.title()])}]
                if item["forbidden_set"]:
                    self.assertTrue(grade.score(broad, item["floor_set"], set(), item["forbidden_set"])["violation"])
        self.assertEqual(seen, expected)
