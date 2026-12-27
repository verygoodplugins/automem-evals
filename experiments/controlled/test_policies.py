"""Offline checks for the paired live policy experiment."""

import unittest
from unittest.mock import Mock

from policies import ARMS, abstentions, fixtures, measure, summarize


class PolicyExperiment(unittest.TestCase):
    def test_baseline_omits_interventions(self):
        call = Mock(return_value={"results": [{"id": "a"}]})
        params = dict(query="When?", limit=1)
        self.assertEqual(measure(call, params, {"a": "item"}, "default")[0], ["item"])
        call.assert_called_once_with("/recall", **params)

    def test_rejects_missing_interventions_and_leaks(self):
        hit = {"id": "a"}
        for arm, payload in [
            ("selective", {}),
            ("always", {}),
            ("evidence", {}),
            ("default", {"expansion": {"enabled": True}}),
            (
                "both",
                {
                    "expansion": {"mode": "selective", "expanded_count": 2},
                    "evidence_check": {"status": "supported"},
                },
            ),
            ("evidence", {"evidence_check": {"status": "abstained"}}),
            ("default", {"results": [hit, hit]}),
            (
                "default",
                {
                    "results": [
                        {
                            "id": "a",
                            "relations": [
                                {"memory": {"id": "foreign", "content": "hidden"}}
                            ],
                        }
                    ]
                },
            ),
        ]:
            with self.subTest(arm=arm, payload=payload), self.assertRaises(
                RuntimeError
            ):
                measure(
                    Mock(return_value={"results": [hit], **payload}),
                    {"limit": 2},
                    {"a": "item"},
                    arm,
                )

    def test_fixture_integrity(self):
        for name, docs, dates, cutoff, edges, cases, k in fixtures():
            for a, b, _ in edges:
                self.assertIn(a, docs)
                self.assertIn(b, docs)
            self.assertTrue(all(dates[key] <= cutoff for key in docs))
            self.assertNotIn("foreign", docs)
            for _, _, gold in cases:
                self.assertLessEqual(len(gold), k)
                self.assertTrue(set(gold) <= docs.keys())
                self.assertNotIn("old", gold)

    def test_unanswerable_questions_require_empty_despite_reference_sessions(self):
        date = "2024/01/01 (Mon) 00:00"
        sample = dict(
            question_id="q_abs",
            question_type="user",
            question="Who?",
            question_date=date,
            haystack_session_ids=["a"],
            answer_session_ids=["a"],
            haystack_dates=[date],
            haystack_sessions=[[dict(role="user", content="Hi")]],
        )
        duplicate = dict(
            sample,
            haystack_session_ids=["a", "a"],
            haystack_dates=[date, date],
            haystack_sessions=sample["haystack_sessions"] * 2,
        )
        cases = list(abstentions([sample, duplicate, dict(sample, question_id="q")]))
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0][5], [("user", "Who?", [])])

    def test_preserves_inconclusive_count(self):
        data = {
            arm: {
                "pass": True,
                "ms": 3,
                "count": 5,
                "expanded": 0,
                "status": "inconclusive",
            }
            for arm in ARMS
        }
        summary = summarize([data])
        self.assertEqual(summary["both"]["inconclusive"], 1)
        self.assertEqual(summary["both"]["returned"], 5)
