"""Offline checks for the chronological fixtures and evidence oracle."""

import json
import unittest
from pathlib import Path

import pilot


class PilotTests(unittest.TestCase):
    def test_histories(self):
        fixture = json.loads(
            Path(pilot.__file__).with_name("projects.json").read_text()
        )
        self.assertEqual(set(fixture), {"dev", "holdout"})
        all_text = set()
        for split, projects in fixture.items():
            self.assertEqual(len(projects), 10)
            active, retired, seen = set(), set(), set()
            for day, expected in zip(pilot.DAYS, [60, 120, 140, 150], strict=True):
                docs, links, removed, probes = pilot.events(projects, split, day)
                self.assertFalse(seen.intersection(docs))
                for doc in docs.values():
                    self.assertNotIn(doc["content"], all_text)
                    # The frozen worker scans a JSON envelope for retired text.
                    text = doc["content"]
                    self.assertEqual(json.dumps(text, ensure_ascii=False)[1:-1], text)
                    all_text.add(text)
                    self.assertNotIn("expected", doc)
                seen.update(docs)
                active.update(docs)
                self.assertEqual(len(seen), expected)
                self.assertTrue(set(removed) <= active)
                retired.update(removed)
                active.difference_update(removed)
                for a, b in links:
                    self.assertIn(a, active)
                    self.assertIn(b, active)
                for name, kind, _, required in probes:
                    self.assertTrue(
                        set(required) <= (retired if kind == "history" else active)
                    )
                    self.assertTrue(all(k.startswith(name + "/") for k in required))
                    if kind == "absence":
                        self.assertEqual(day, 90)
                        self.assertIn(name + "/withdrawal", required)
                        self.assertIn(name + "/new", retired)

    def test_proof_and_limits(self):
        row = {
            "memory": {"content": "gateway"},
            "relations": [{"memory": {"id": "old"}}],
        }
        self.assertEqual(
            pilot.measure([row], ["gateway", "owner"], ["owner"]), (0, 0, 1)
        )
        row["relations"][0]["memory"]["content"] = "owner"
        self.assertEqual(
            pilot.measure([row], ["gateway", "owner"], ["owner"]), (1, 1, 2)
        )
        self.assertEqual(
            pilot.measure([row], ["gateway", "owner"], ["owner"], budget=1), (0, 1, 1)
        )
        self.assertEqual(
            pilot.measure([{}] * 5 + [row], ["gateway"], ["owner"]), (0, 1, 0)
        )
        self.assertEqual(pilot.measure([], ["withdrawal"], []), (0, 0, 0))

    def test_controls(self):
        self.assertEqual(
            pilot.controls(),
            [
                "missing_links",
                "duplicate_clusters",
                "excessive_decay",
                "invalid_current",
            ],
        )
        self.assertEqual(
            pilot.audit({("a", "b")}, {("b", "a")}, [], [], set(), set())[
                "missing_links"
            ],
            1,
        )


class ReadbackTests(unittest.TestCase):
    def test_partial_fallback_and_retired_evidence(self):
        row = {"id": "current", "relations": [{"memory": {"id": "old"}}]}
        result = {
            "results": [row],
            "vector_search": {"enabled": True, "matched": False},
        }
        with self.assertRaises(AssertionError):
            pilot.verify_response(result, "current", {"old"})
        result["vector_search"]["matched"] = True
        pilot.verify_response(result, "current", {"old"})
        row["relations"][0]["memory"]["summary"] = "retired"
        with self.assertRaises(AssertionError):
            pilot.verify_response(result, "current", {"old"})
        row["id"] = "old"
        row["relations"] = []
        with self.assertRaises(AssertionError):
            pilot.verify_response(result, "current", {"old"})
        pilot.verify_response(result, "history", {"old"})
