"""Offline negative controls for the optional annual dispatcher."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import annual
import run


def result():
    return dict(days=365, rate=0.01, memories=5000, passes=364,
                jobs=dict(decay=364, creative=52, cluster=12, forget=0, identity=0),
                probes=105, scored=728649, verified=728649, final_pairs=4990,
                cache_hits=5155, supported=103, abstained=2, replay_s=350,
                evidence=dict(answerable=103, required_id_found=103, required_text_found=103,
                              unanswerable=2, forbidden_id_found=0),
                rank_digest="c4b653a4ef3098f603c2ccc142dfa28d6157b2f839dd9c6581fd81aac01e672b")


class AnnualTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(run, "RUNS", self.home / "runs"))
        self.receipt = self.home / "nightly.json"
        self.steps = [
            ("comparison", [dict(mode=m, duration_s=1) for m in ("bulk", "stock")]),
            ("sizing", [dict(n=5000, duration_s=20)]),
            ("year", result()),
        ]

    def test_exact_coverage(self):
        run.validate("annual", result())
        for field in result():
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                run.validate("annual", dict(result(), **{field: 0}))
        with self.assertRaises(RuntimeError):
            run.validate("annual", dict(result(), replay_s=float("nan")))

    def test_partial_or_stale_writes(self):
        graph, vectors = Mock(), Mock()
        point = SimpleNamespace(id="a", payload={"relevance_score": 0.6})
        graph.query.return_value.result_set = [("a", 0.6)]
        vectors.retrieve.return_value = [point]
        check = lambda: annual.readback(graph, vectors, "synthetic", {"a": 0.6})
        self.assertEqual(check(), 1)
        for points in ([], [point, point], [SimpleNamespace(id="b")]):
            vectors.retrieve.return_value = points
            with self.assertRaises(RuntimeError):
                check()
        vectors.retrieve.return_value = [point]
        point.payload["relevance_score"] = 0.5
        with self.assertRaisesRegex(RuntimeError, "Vector"):
            check()
        for rows in ([], [("b", 0.6)], [("a", 0.6)]*2, [("a", 0.5)]):
            graph.query.return_value.result_set = rows
            with self.assertRaisesRegex(RuntimeError, "Graph|eligibility"):
                check()

    def test_opt_in_and_failed_retry(self):
        with patch.object(run, "output", side_effect=[run.EVALS, run.PRODUCT, run.ANNUAL]*2), \
                patch.object(run, "trial", side_effect=self.steps+self.steps[:2]+[TimeoutError]) as trial:
            run.main("nightly-annual")
            self.assertEqual([c.args[0] for c in trial.call_args_list], ["compare", "timing", "annual"])
            receipt = json.loads(self.receipt.read_text())
            self.assertEqual((receipt["state"], receipt["annual_evals"]), ("passed", run.ANNUAL))
            self.assertEqual(receipt["annual_result"], result())
            with self.assertRaises(TimeoutError):
                run.main("nightly-annual")
            failed = json.loads(self.receipt.read_text())
            self.assertEqual((failed["state"], failed["phase"]), ("failed", "annual"))
            self.assertNotIn("annual_result", failed)

    def test_pin_mismatch(self):
        with patch.object(run, "output", side_effect=[run.EVALS, run.PRODUCT, "other"]), \
                patch.object(run, "trial") as trial, self.assertRaises(RuntimeError):
            run.main("nightly-annual")
        trial.assert_not_called()

    def test_budget(self):
        with patch.object(run, "verify_github_pins"), patch.object(run, "trial", side_effect=self.steps) as trial, \
                patch.object(run.time, "monotonic", side_effect=[0, 240]), self.assertRaises(RuntimeError):
            run.main("nightly-annual")
        self.assertEqual(trial.call_count, 2)
