"""Run with python3 -m unittest from this directory. No model or network required."""

import copy
import unittest

from score import compare, metrics, score
from worker import MODEL, REV


def run(weight, ranks):
    return {
        "weight": weight,
        "ranks": ranks,
        "rel": [[0.4] * len(row) for row in ranks],
        "scores": [[0.8 - item / 100 + weight * 0.4 for item in row] for row in ranks],
    }


class EvidenceTest(unittest.TestCase):
    def test_counts_by_question_and_prefix(self):
        rows = [list(range(10)), [1, 0]]
        summary = metrics(rows, [{0, 4, 5, 6, 8, 9}, {0}])
        self.assertEqual(summary["1"]["any"], 1)
        self.assertEqual(summary["5"]["all"], 1)
        self.assertEqual(summary["5"]["sources"], 3)
        self.assertEqual(summary["10"]["sources"], 7)
        self.assertEqual(summary["10"]["all"], 2)
        self.assertLess(summary["ndcg10"], 1)

    def test_repeated_memory_cannot_count_twice(self):
        with self.assertRaises(AssertionError):
            metrics([[1, 1]], [{1}])

    def test_order_changes_and_evidence_changes_are_distinct(self):
        base = run(0, [list(range(6))] * 3)
        candidate = run(0.25, [[1, 0, 2, 3, 4, 5], [0, 1, 2, 3, 5, 4], [0, 1, 2, 3, 5, 4]])
        result = compare(base, candidate, [{0}, {4}, {5}])
        self.assertEqual((result["top1"], result["top5_order"], result["top5_members"]), (1, 3, 2))
        self.assertEqual((result["gain"], result["loss"]), (1, 1))
        self.assertEqual(result["checks"], 18)
        self.assertEqual(result["max_error"], 0)
        candidate["scores"][0][0] -= 0.1
        self.assertEqual(compare(base, candidate, [{0}, {4}, {5}])["max_error"], 0.1)

    def test_reject_unreliable_runs(self):
        key = [{"group": i // 5, "pair": i % 5, "gold": [0]} for i in range(25)]
        base = run(0, [[0, 1] for _ in key])
        sweep = [base, run(0.25, [[1, 0] for _ in key]), copy.deepcopy(base)]
        stages = [
            {"age": age, "range": [0.4, 0.4], "runs": runs}
            for age, runs in [(None, [base]), (0, sweep), (30, sweep)]
        ]
        data = {
            "receipt": {
                "state": "passed",
                "cleaned": True,
                "sha": REV,
                "id": "test",
                "script_sha256": "a",
                "fixture_sha256": "b",
            },
            "metrics": {
                "model": MODEL,
                "unexpected_embeddings": 0,
                "queries": 25,
                "digest": "c",
                "writes": 10,
                "stages": stages,
            },
        }
        self.assertEqual(score(data, key)["sources"], 25)
        for section, field, value in [
            ("receipt", "cleaned", False),
            ("metrics", "model", "fallback"),
            ("metrics", "unexpected_embeddings", 1),
            ("metrics", "queries", 24),
        ]:
            with self.subTest(field=field):
                bad = copy.deepcopy(data)
                bad[section][field] = value
                with self.assertRaises(AssertionError):
                    score(bad, key)
        with self.assertRaises(AssertionError):
            score(data, key[:-1])
        sweep[-1]["ranks"][0].reverse()
        with self.assertRaises(AssertionError):
            score(data, key)
