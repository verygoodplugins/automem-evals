"""Offline selector, scoring, graph construction and replay guardrails."""

import json
import unittest

import path_bundle
import path_cases
import path_report
import path_trial
import paths
import pilot
from gateway import row_words
from test_gateway import record

QUERY = "Who handles the upstream billing system used by Orion?"


def branch(key, service, area, incidental=None):
    row = record(key, f"Orion uses {service}.", f"Ari owns {service}.")
    for kind, name in (("PART_OF", area), ("RELATES_TO", incidental)):
        if name:
            row["relations"].append(
                {"type": kind, "memory": {"content": f"Orion {name} subsystem."}}
            )
    return row


class PathTests(unittest.TestCase):
    def setUp(self):
        self.base = [
            record(i, f"Orion operations note for shift {i}.") for i in range(5)
        ]
        self.left = branch(40, "Star", "billing", "search")
        self.right = branch(50, "Arc", "search", "billing")
        self.pool = [self.left, self.right]

    def choose(self, pool, typed=True, query=QUERY, base=None):
        base = self.base if base is None else base
        return paths.resolve(query, "current", base, base, pool, typed)

    def test_selects_both_directions_without_order_hint(self):
        for pool in [self.pool, self.pool[::-1]]:
            self.assertIs(self.choose(pool, False), self.base)
            result = self.choose(pool)
            self.assertIs(result[-1], self.left)
            self.assertIs(result[0], self.base[0])
            self.assertLessEqual(
                sum(map(row_words, result)), sum(map(row_words, self.base))
            )
            self.assertIs(
                self.choose(pool, query=QUERY.replace("billing", "search"))[-1],
                self.right,
            )
            self.assertEqual(
                self.choose(path_trial.corrupt(pool))[-1]["id"], self.right["id"]
            )

    def test_oversized_tail_does_not_fund_a_replacement(self):
        for inline in (False, True):
            with self.subTest(inline=inline):
                rows = [record(i, "note " * 10) for i in range(4)]
                if inline:
                    rows[-1]["relations"] = [{"memory": {"summary": "large " * 70}}]
                else:
                    rows.append(record(4, "large " * 70))
                self.assertEqual(pilot.measure(rows, [], [])[2], 40)
                result = self.choose(self.pool, base=rows)
                self.assertIs(result[-1], self.left)
                self.assertEqual(sum(map(row_words, result)), 32)
                self.assertEqual(pilot.measure(result, [], [])[2], 32)

    def test_refuses_missing_ambiguous_or_unaffordable_evidence(self):
        self.assertIs(self.choose([self.left]), self.base)
        self.assertIs(
            self.choose(self.pool, query=QUERY.replace("billing", "invoices")),
            self.base,
        )
        self.assertIs(
            self.choose(
                self.pool, query=QUERY.replace("billing", "billing and search")
            ),
            self.base,
        )
        self.left["relations"][1]["memory"] = {"id": "hidden"}
        self.assertIs(self.choose(self.pool), self.base)
        self.left["relations"][1]["memory"] = {"content": "billing " * 50}
        self.assertIs(self.choose(self.pool), self.base)

    def test_existing_link_to_other_service_and_direct_guards(self):
        rows = [self.right, *self.base[1:]]
        self.assertTrue(paths.needs_search(QUERY, "current", rows, True))
        self.assertIs(self.choose(self.pool, base=rows)[-1], self.left)
        for q, mode in [
            (QUERY, "history"),
            ("Who owns Orion?", "current"),
            (
                "Who is on call for Orion operations note updates despite upstream changes?",
                "current",
            ),
        ]:
            self.assertFalse(paths.needs_search(q, mode, rows, True))
        self.assertFalse(paths.needs_search(QUERY, "current", [self.left], True))

    def test_bundles_and_graph(self):
        for name, *_ in path_report.CONFIGS:
            code = path_bundle.build(name)
            self.assertEqual(code.count("class Study:"), 1)
            self.assertNotIn("from paths import", code)
            self.assertIn("assert pairs == explicit", code)
        projects = json.loads((path_bundle.HERE / "paths.json").read_text())["dev"]
        active, seen, edges = set(), set(), set()
        for day in pilot.DAYS:
            docs, links, retired, probes = path_cases.events(projects, "dev", day)
            self.assertFalse(set(docs) & seen)
            active.update(docs)
            seen.update(docs)
            active.difference_update(retired)
            for a, b, *kind in links:
                self.assertTrue({a, b} <= active)
                edges.add((a, b, kind[0] if kind else "RELATES_TO"))
            for name, kind, _, required in probes:
                self.assertTrue(
                    set(required) <= (seen - active if kind == "history" else active)
                )
                if kind in {"literal", "paraphrase"}:
                    route, owner, scope = required
                    self.assertIn((route, scope, "PART_OF"), edges)
                    self.assertIn((route, owner, "RELATES_TO"), edges)
        self.assertEqual((len(seen), len(edges)), (200, 70))

    def test_receipt_rejects_context_increase(self):
        row = [
            1,
            "Example",
            "literal",
            [True, True, True],
            [[0, 30, 0, 0], [0, 30, 0, 0], [1, 31, 1, 0], [0, 30, 0, 0]],
            True,
        ]
        run = {
            "study": {"pairs": [row], "extra_ms": [1]},
            "model": pilot.MODEL,
            "counts": {"api_calls": 1, "vector_matches": 1, "hierarchy": 20},
            "days": {"90": {"written": 70, "documents": 200}},
            "hits": [[0, 0, 35]],
        }
        with self.assertRaises(AssertionError):
            path_report.audit(run, [(1, "Example", "literal")])
