"""Frozen selection-rule checks using synthetic drafts and visible text only."""

import os
import unittest
from unittest.mock import call, patch

import answer_rerank as ar


class RerankTests(unittest.TestCase):
    def test_only_two_drafts(self):
        for drafts in ([], ["one"], ["one", "two", "three"], "xy"):
            with self.subTest(drafts=drafts), self.assertRaises(ValueError):
                ar.rerank("Which?", drafts, ["one"])

    def test_no_override_of_explicit_abstention_or_identical_answer(self):
        with patch.object(ar, "verify_answer") as verify:
            for draft in ["Unknown.", "Not provided", "I don't know.", "", "??", None]:
                for drafts in ([draft, "blue"], ["blue", draft]):
                    with self.subTest(drafts=drafts):
                        self.assertEqual(ar.rerank("Which?", drafts, ["blue"]), 0)
            self.assertEqual(ar.rerank("Which?", ("Blue", "The blue!"), ["blue"]), 0)
            verify.assert_not_called()

    def test_joint_floor_and_margin(self):
        cases = [
            (0.0, 0.499, 0),  # enough gain but insufficient support
            (0.3, 0.5, 1),
            (0.4, 0.6, 1),  # floating-point subtraction at the margin
            (0.401, 0.6, 0),
            (0.7, 0.7, 0),
            (0.9, 0.2, 0),
            (0.1, 0.9, 1),
        ]
        for first, second, expected in cases:
            with self.subTest(first=first, second=second):
                with patch.object(
                    ar, "verify_answer", side_effect=[(first, 1), (second, 0)]
                ):
                    self.assertEqual(
                        ar.rerank("Which?", ["red", "blue"], ["blue", "red"]),
                        expected,
                    )

    def test_scores_original_drafts_against_the_same_passages(self):
        docs = ["blue", "red", "green"]
        drafts = ["The red.", "Green"]
        with patch.object(
            ar, "verify_answer", side_effect=[(0.1, 1), (0.93, 2)]
        ) as verify:
            self.assertEqual(ar.rerank("Which?", drafts, docs), 1)
            self.assertEqual(
                verify.call_args_list, [call("Which?", draft, docs) for draft in drafts]
            )
            self.assertTrue(all(c.args[2] is docs for c in verify.call_args_list))
        self.assertEqual(docs, ["blue", "red", "green"])
        self.assertEqual(drafts, ["The red.", "Green"])

    def test_missing_or_invalid_score_keeps_incumbent(self):
        for invalid in [
            None,
            (float("nan"), 0),
            (float("inf"), 0),
            (-0.1, 0),
            (1.1, 0),
        ]:
            for scores in ([invalid, (1.0, 0)], [(0.0, 0), invalid]):
                with self.subTest(scores=scores):
                    with patch.object(ar, "verify_answer", side_effect=scores):
                        self.assertEqual(
                            ar.rerank("Which?", ["red", "blue"], ["blue"]), 0
                        )

    def test_model_failure_reaches_harness(self):
        with patch.object(ar, "verify_answer", side_effect=RuntimeError("unavailable")):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                ar.rerank("Which?", ["red", "blue"], ["blue"])

    @unittest.skipUnless(os.getenv("AUTOMEM_VERIFIER_MODEL_DIR"), "local BERT model")
    def test_local_bert_reverses_only_the_unsupported_incumbent(self):
        docs = ["Paris is in France."]
        for drafts, expected in [(["Italy", "France"], 1), (["France", "Italy"], 0)]:
            self.assertEqual(ar.rerank("Where is Paris?", drafts, docs), expected)
