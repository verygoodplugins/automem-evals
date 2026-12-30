"""Offline gate, selection, budget and runner assembly checks."""

import json
import unittest
from pathlib import Path

import blind
import bundle
import challenge
import gateway
import gateway_report

QUERY = "Whom should I page for the service behind Orion?"


def record(key, text, neighbor=None):
    row = {"id": key, "memory": {"content": text}, "relations": []}
    if neighbor:
        row["relations"].append({"type": "RELATES_TO", "memory": {"content": neighbor}})
    return row


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.base = [record(i, f"Orion planning note for week {i}.") for i in range(5)]
        self.bridge = record(9, "Orion sends jobs to Halley.", "Halley belongs to Ali.")

    def test_budget_and_first_result(self):
        out = gateway.select(QUERY, "current", self.base, [self.bridge])
        self.assertEqual(out, [*self.base[:3], self.bridge])
        self.assertLessEqual(
            sum(map(gateway.row_words, out)), sum(map(gateway.row_words, self.base))
        )
        self.assertIs(
            gateway.select(QUERY, "current", self.base, [self.bridge], budget=8),
            self.base,
        )
        long = record(11, "Orion to Halley.", "Halley " + "note " * 24)
        self.assertIs(gateway.select(QUERY, "current", self.base, [long]), self.base)

    def test_direct_or_ambiguous_keeps_original(self):
        for text in (
            "Who is behind the Orion launch?",
            "Who manages Orion?",
            "What database backs Orion?",
            "Whom should I page for the service behind Orion and Nova?",
            "Who runs the upstream service?",
        ):
            self.assertFalse(gateway.should_retry(text, "current", self.base))
        self.assertFalse(gateway.should_retry(QUERY, "history", self.base))
        self.assertFalse(gateway.should_retry(QUERY, "current", [self.bridge]))
        for candidate in (
            [],
            [self.bridge, self.bridge],
            [record(12, "Orion uses Halley", "Bex owns Ceres")],
            [record(13, "OrionX uses Halley", "Bex owns Halley")],
        ):
            self.assertIs(
                gateway.select(QUERY, "current", self.base, candidate), self.base
            )

    def test_ambiguous_pairs_and_oversized_tail(self):
        other = record(10, "Orion via Nova.", "Nova has a guide.")
        other["relations"] *= 2
        self.assertIs(
            gateway.select(QUERY, "current", self.base, [other, self.bridge]), self.base
        )
        rows = [*self.base[:-1], record(11, "irrelevant " * 120)]
        self.assertIs(
            gateway.select(QUERY, "current", rows, [self.bridge])[-1], self.bridge
        )

    def test_literal_direct_veto(self):
        text = "Who handles the upstream partner for Orion account setup?"
        self.assertTrue(gateway.should_retry(text, "current", self.base))
        current = [
            record(12, "Orion account setup is managed by Tess."),
            *self.base[1:],
        ]
        self.assertFalse(gateway.should_retry(text, "current", current))

    def test_reject_incomplete_or_oversized_pairs(self):
        before = [0, 0, 20]
        for after in ([1, 0, 21], [1, 1, 18]):
            study = {
                "pairs": [[1, "Orion", "dependency", before, after, 1, 1, 4]],
                "wide": [before],
                "extra_ms": [1],
            }
            with self.assertRaises(AssertionError):
                gateway_report.pairs(
                    study, {"hits": [before]}, [(1, "Orion", "dependency")]
                )
        with self.assertRaises(AssertionError):
            gateway_report.pairs(
                {"pairs": []}, {"hits": [before]}, [(1, "Orion", "dependency")]
            )

    def test_hidden_or_ambiguous_neighbors(self):
        row = self.bridge
        edge = row["relations"][0]
        edge["type"] = "SIMILAR_TO"
        self.assertFalse(gateway.supports(row, {"orion"}))
        edge["type"] = "RELATES_TO"
        row["relations"].append(
            {"type": "RELATES_TO", "memory": {"content": "Halley is unassigned"}}
        )
        self.assertFalse(gateway.supports(row, {"orion"}))
        edge["memory"] = {"id": "retired"}
        self.assertTrue(gateway.supports(row, {"orion"}))
        row["relations"].pop()
        self.assertFalse(gateway.supports(row, {"orion"}))

    def test_bundles_and_challenge(self):
        for ext, extra, final in [
            ("gateway_trace.py", False, False),
            ("gateway_trial.py", False, False),
            ("gateway_trial.py", True, False),
            ("gateway_trial.py", False, True),
        ]:
            code = bundle.build(ext, extra, final)
            self.assertEqual(code.count("study.observe("), 1)
            self.assertIn("class Study:", code)
            self.assertEqual("ROUTES =" in code, extra or final)
            self.assertEqual("NEW_ROUTES =" in code, final)
            self.assertNotIn("from pilot import", code)
            self.assertNotIn("from gateway import", code)
            compile(code, "trial.py", "exec")
        for module, fixture in [(challenge, "challenge.json"), (blind, "blind.json")]:
            self.check_fixture(module, fixture)

    def check_fixture(self, module, fixture):
        projects = json.loads(Path(__file__).with_name(fixture).read_text())["dev"]
        active, seen = set(), set()
        for day in (1, 7, 30, 90):
            docs, links, retired, probes = module.events(projects, "dev", day)
            self.assertFalse(seen.intersection(docs))
            active.update(docs)
            seen.update(docs)
            active.difference_update(retired)
            for a, b in links:
                self.assertTrue({a, b} <= active)
            for name, kind, _, required in probes:
                self.assertTrue(
                    set(required) <= (seen - active if kind == "history" else active)
                )
                self.assertTrue(all(k.startswith(name + "/") for k in required))
