"""Offline checks for the exact prompt difference, replay and reader scoring."""

import hashlib
import unittest
from collections import Counter

import replay
import score


class WriterGuidanceTests(unittest.TestCase):
    def test_only_guidance_changes(self):
        for suffix in ("", "_reverse"):
            before = replay.packet("current" + suffix)
            after = replay.packet("guidance" + suffix)
            self.assertNotIn(replay.GUIDANCE, before)
            self.assertEqual(after.replace(replay.GUIDANCE + "\n\n", ""), before)
            self.assertEqual(before.count("Discussion\n"), 12)
        self.assertNotIn("Who should I contact", before)

    def test_annotated_decisions(self):
        # The semantic audit applies only to these 48 texts. Re-read changes before crediting them.
        self.assertEqual(
            hashlib.sha256((replay.HERE / "decisions.json").read_bytes()).hexdigest(),
            "a502783179cb1cca0cdc653ce502e57dd989faa3be037ecc014affda81d68d11",
        )

    def test_same_recalled_records_and_project_order(self):
        f = replay.fixture()
        self.assertEqual(len(f["links"]), 36)
        self.assertEqual(
            Counter(q[0] for q in f["probes"]),
            {"direct": 24, "decision": 12, "named": 16, "paraphrase": 16},
        )
        first = f["stores"]["current"]
        for store in f["stores"].values():
            self.assertEqual(list(store), list(first))
            for k, doc in store.items():
                if doc["type"] != "Decision":
                    self.assertEqual(first[k], doc)
            for _, _, required in f["probes"]:
                self.assertTrue(set(required) <= store.keys())

    def test_inline_text_and_fragments(self):
        store = {
            "route": {"content": "Red uses Rook"},
            "contact": {"content": "Call Sage"},
        }
        required = ["route", "contact"]
        self.assertEqual(
            score.score([["route", "contact"]], store, required, 5), (1, 5, 1)
        )
        self.assertEqual(
            score.score([["route", -1, "contact"]], store, required, 5), (0, 4, 1)
        )
        self.assertEqual(
            score.score([["route", "contact"]], store, ["contact"], 5), (1, 5, 6)
        )

    def test_missing_and_duplicate_sources(self):
        store = {
            "route": {"content": "Red uses Rook"},
            "contact": {"content": "Call Sage"},
        }
        self.assertEqual(
            score.score([["route", "route"]], store, ["contact"], 6), (0, 6, 6)
        )
        with self.assertRaises(AssertionError):
            score.score([["missing"]], store, ["route"], 6)
