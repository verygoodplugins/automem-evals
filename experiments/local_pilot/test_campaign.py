"""Cross-component tests with temporary ledgers. No network, model or Docker."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from experiments.local_pilot import (
    briefing,
    briefing_reader,
    campaign,
    campaign_report,
    judge_controls,
    reader_review,
)
from experiments.local_pilot.historical.evaluate import blinded


class TestCampaign(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)

    def test_real_cache_across_rates_and_restarts(self):
        first = campaign.run_arm(self.path, 0.01, 30, 100, False)
        other = campaign.run_arm(self.path, 0.005, 30, 100, True)
        again = campaign.run_arm(self.path, 0.01, 30, 100, True)
        self.assertEqual(first["jobs"]["decay"], 29)
        self.assertNotEqual(first["graph_digest"], other["graph_digest"])
        self.assertEqual(first["rank_digest"], other["rank_digest"])
        self.assertEqual(first["cache"]["new"], other["cache"]["hits"])
        self.assertEqual(first["cache"]["extract"], 101)
        self.assertEqual(first["cache"]["supported"], first["evidence_checks"]["answerable"])
        self.assertEqual(first["cache"]["abstained"], first["evidence_checks"]["unanswerable"])
        campaign.compare(first, again)
        for key in ("jobs", "affected", "evidence_digest", "graph_digest", "vector_digest"):
            with self.assertRaises(RuntimeError):
                campaign.compare(first, {**again, key: None})
        with self.assertRaises(RuntimeError):
            campaign.compare(first, {**again, "cache": {"new": 1}})

    def test_report_rejects_partial_or_uncached_repeats(self):
        cold = {
            "schema_version": 1,
            "mode": "cold",
            "parity": {"fingerprint": "test"},
            "paid_usd": 0,
            "generative_requests": 0,
            "arms": [
                campaign.run_arm(self.path, rate, 30, 100, i > 0)
                for i, rate in enumerate(briefing.RATES)
            ],
        }
        warm = dict(
            cold,
            mode="warm",
            arms=[campaign.run_arm(self.path, rate, 30, 100, True) for rate in briefing.RATES],
        )
        stores = deepcopy(warm)
        stores["mode"] = "store_repeat"
        for arm in stores["arms"]:
            arm["stores"] = {
                "counts": {
                    "decay_passes": 29,
                    "score_pairs": arm["affected"]["scored"],
                    "final_pairs_verified": arm["vectors"],
                    "max_graph_error": 0,
                }
            }
        runs = [cold, warm, stores]
        self.assertIs(campaign_report.checked(runs, 30, 100), stores)
        for field, key in (
            ("ledger_total", "acknowledged"),
            ("cache", "supported"),
            ("cache", "new"),
            ("stores", "final_pairs_verified"),
        ):
            with self.subTest(field=field, key=key):
                copy = deepcopy(runs)
                target = copy[2]["arms"][2][field]
                if field == "stores":
                    target = target["counts"]
                target[key] = target.get(key, 0) + 1
                with self.assertRaises(RuntimeError):
                    campaign_report.checked(copy, 30, 100)

    def test_reader_never_receives_labels_or_score(self):
        requests = []
        original = campaign.generate

        def observe(request):
            requests.append(json.loads(request.prompt))
            return original(request)

        f = campaign.Fixture(self.path)
        self.addCleanup(f.worker.close)
        request = {
            "query": "Orchard parcel 9 permit reference?",
            "labels": {"required_facts": ["O-00009"]},
        }
        hits = [
            {
                "id": "secret",
                "score": 123,
                "content": "Orchard parcel 9. The permit reference is O-00009.",
            }
        ]
        with patch.object(campaign, "generate", observe):
            f.evaluate("today", request, hits)
            request["labels"]["required_facts"] = ["O-99999"]
            f.evaluate("today", request, hits)
        self.assertEqual(requests, [{"query": request["query"], "quotes": [hits[0]["content"]]}])
        self.assertEqual(f.counter["hits"], 1)
        self.assertEqual(f.counter["supported"], 1)

    def test_rate_change_detects_scores_without_rank_change(self):
        first = {"ranked": {"a": ["x"]}, "scores": {"a": {"x": 0.25}}, "packets": {"a": ["foo"]}}
        second = {**first, "scores": {"a": {"x": 0.50}}}
        self.assertEqual(
            briefing.delta(first, second),
            {"changed_scores": 1, "changed_rankings": 0, "changed_text": 0},
        )

    def test_answer_must_be_supported_in_full(self):
        packet = {"quotes": ["Nell was the insurance agent."]}
        self.assertEqual(briefing_reader.score(packet, "**Nell**", "Nell")["supported_answer"], 1)
        longer = briefing_reader.score(packet, "Nell Green", "Nell")
        self.assertEqual(longer["reference_mentioned"], 1)
        self.assertEqual(longer["supported_answer"], 0)
        self.assertEqual(longer["unsupported_attempt"], 1)
        self.assertEqual(briefing_reader.score(packet, "Nellie", "Nell")["reference_mentioned"], 0)
        self.assertEqual(
            briefing_reader.score(packet, "Unknown.", "Ali")["appropriate_abstention"], 1
        )

    def test_independent_judge_formats(self):
        pairs = list(judge_controls.pairs())
        self.assertEqual(len(pairs), 20)
        payload = blinded(pairs[0], False)
        self.assertNotIn("gold", payload)
        self.assertTrue(judge_controls.valid("A correct stale", payload, indexed=True))
        self.assertFalse(judge_controls.valid("A correct", payload, indexed=True))
        self.assertFalse(
            judge_controls.valid("A correct correct explanation", payload, indexed=True)
        )
        parsed = judge_controls.parse("A correct stale", payload, indexed=True)
        self.assertEqual(parsed["quotes"][0]["span"], payload["A"])
        self.assertEqual(parsed["stale"], ["B"])
        fields = {
            "verdict": "A",
            "A": "invented quote",
            "B": payload["B"],
            "missing": [],
            "stale": ["B"],
        }
        self.assertFalse(judge_controls.valid(json.dumps(fields), payload))
        fields["A"] = payload["A"]
        self.assertTrue(judge_controls.valid(json.dumps(fields), payload))

    def test_blind_reader_review_keeps_each_answer_with_its_packet(self):
        key = "now-0"
        case = {"question": "Which?", "mode": "current"}
        packets = {
            "current": {key: {**case, "quotes": ["First passage"]}},
            "generated_expiry": {key: {**case, "quotes": ["Second passage"]}},
        }
        answers = {"-current-now-0": "First", "-generated_expiry-now-0": "Second"}
        pair = next(reader_review.comparisons(packets, answers))
        swapped = blinded(pair, True)
        self.assertIn("Second passage", swapped["A"])
        self.assertIn("First passage", swapped["B"])
        self.assertNotIn("generated_expiry", json.dumps(swapped))
        self.assertNotIn("gold", swapped)
        packets["current"][key]["mode"] = "history"
        with self.assertRaises(RuntimeError):
            next(reader_review.comparisons(packets, answers))

    def test_selective_review_covers_each_control_without_policy_labels(self):
        controls = ("current", "generated_expiry", "transient_only", "selective_expiry")
        packets, answers = {}, {}
        for n, arm in enumerate(controls):
            packets[arm] = {}
            for kind in ("now", "unique_detail", "history_source"):
                for i in range(5):
                    key = f"{kind}-{i}"
                    packets[arm][key] = {
                        "mode": "fixture",
                        "question": key,
                        "quotes": [f"source {n}"],
                    }
                    answers[f"-{arm}-{key}"] = f"answer {n}"
        pairs = list(reader_review.comparisons(packets, answers, selective=True))
        self.assertEqual(len(pairs), 45)
        for i, pair in enumerate(pairs):
            swapped = blinded(pair, True)
            self.assertIn("answer 3", swapped["A"])
            self.assertIn("source 3", swapped["A"])
            self.assertIn(f"answer {i % 3}", swapped["B"])
            self.assertIn(f"source {i % 3}", swapped["B"])
            self.assertFalse(any(arm in json.dumps(swapped) for arm in controls))


if __name__ == "__main__":
    unittest.main()
