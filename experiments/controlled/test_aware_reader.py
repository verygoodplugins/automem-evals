"""Contract checks for the conversation split, policy replay, and verification gate."""

import unittest
from unittest.mock import patch

from aware_capture import CALIBRATION, TEST, POLICIES
from aware_eval import evaluate, rows
from aware_reader import answer, prompt, should_decline
from aware_report import alignment, calibrate, differences, outcomes, stats
from test_packing_eval import fake_reader


class ReaderTests(unittest.TestCase):
    def test_policies_receive_only_decoded_passages(self):
        reader = fake_reader()
        query = "When did Kim visit?"
        text = ["Session date: June\nKim: I came at 7pm."]
        for mode in ("baseline", "packing", "aware"):
            with patch("aware_reader.verify_answer", return_value=(0.1, 0)) as check:
                plan = prompt(reader, query, text, mode)
                result = answer(reader, query, text, packing=mode, threshold=0.2)
                reader.generate.assert_called_with(plan["prompt"])
                check.assert_called_once_with(query, "7pm", plan["passages"])
                self.assertEqual(
                    result["passages"][result["passage_index"]], plan["passages"][0]
                )
                self.assertEqual(result["answer"], "unknown")
                self.assertTrue(result["rejected"])

    def test_original_prompt_and_inconclusive_check(self):
        args = ("Where?", ["Kim: London."])
        reader = fake_reader()
        with patch("aware_reader.verify_answer", return_value=None) as verify:
            self.assertEqual(answer(reader, *args)["answer"], "7pm")
            verify.assert_not_called()
            reader.generate.assert_called_once_with(reader.prompt(*args))
            self.assertFalse(answer(reader, *args, threshold=0.1)["rejected"])
        self.assertFalse(should_decline(0.1, 0.1))
        with self.assertRaises(ValueError):
            should_decline(1, float("nan"))
        with self.assertRaises(ValueError):
            prompt(reader, *args, "unsupported")

    def test_shared_decode_and_reference_independence(self):
        reader = fake_reader()
        args = (reader, "When?", {"a": "Kim: 7pm."}, {k: ["a"] for k in POLICIES})
        with patch("aware_eval.verify_answer", return_value=(0.05, 0)), patch(
            "reader_policy.assess_support", return_value="supported"
        ):
            positive = evaluate(*args, "7pm", ["a"])
            negative = evaluate(*args, None, [])
        self.assertEqual(positive["decodes"], 1)
        self.assertEqual(negative["decodes"], 1)
        self.assertEqual(reader.generate.call_count, 2)
        data = [dict(positive, positive=True), dict(negative, positive=False)]
        verified = stats(list(outcomes(data, "default", "aware", 0.1)))
        self.assertEqual(verified["false_abstentions"], 1)
        self.assertEqual(verified["correct_abstentions"], 1)
        self.assertEqual(verified["exact"], 0)
        self.assertEqual(verified["f1"], 0)

    def test_reject_foreign_text_and_duplicate_results(self):
        case = ("conv-41", {"a": "hello"}, None, None, None, [("5", "Who?", [])], 5)
        q = dict(dataset=case[0], query="Who?", lists={k: ["a"] for k in POLICIES})
        trace = dict(docs=[["a", "hello"]], questions=[q])
        self.assertEqual(len(list(rows(case, [None], trace))), 1)
        q["lists"]["default"] = ["a", "a"]
        with self.assertRaisesRegex(ValueError, "invalid retrieval lists"):
            list(rows(case, [None], trace))
        trace["docs"][0][1] = "changed"
        with self.assertRaisesRegex(ValueError, "invalid captured text"):
            list(rows(case, [None], trace))


class ComparisonTests(unittest.TestCase):
    def test_alignment_excludes_missing_scores_and_counts_ties(self):
        data = [
            dict(correct=True, support=(0.5, 0)),
            dict(correct=False, support=(0.5, 0)),
            dict(correct=False, support=(0.1, 0)),
            dict(correct=True, support=None),
        ]
        self.assertEqual(alignment(data), dict(correct=1, incorrect=2, auc=0.75))
        self.assertIsNone(alignment(data[:1])["auc"])

    def test_split_and_calibration_constraint(self):
        self.assertTrue(set(CALIBRATION).isdisjoint(TEST))
        examples = []
        for scope in CALIBRATION:
            for score, positive in (
                (0.8, True),
                (0.06, True),
                (0.7, True),
                (0.02, False),
            ):
                mode = dict(
                    support=(score, 0),
                    abstain=False,
                    correct=positive,
                    empty=False,
                    f1=1 if positive else None,
                    tokens=50,
                    visible=positive,
                )
                examples.append(
                    dict(
                        scope=scope,
                        positive=positive,
                        results=dict(default=dict(modes=dict(packing=mode))),
                    )
                )
        self.assertEqual(calibrate(examples)["threshold"], 0.05)
        examples[0]["scope"] = TEST[0]
        with self.assertRaisesRegex(ValueError, "calibration"):
            calibrate(examples)

    def test_paired_wins_losses(self):
        y, n = dict(correct=True), dict(correct=False)
        self.assertEqual(differences([y, n, n], [n, y, y]), dict(wins=2, losses=1, p=1))
