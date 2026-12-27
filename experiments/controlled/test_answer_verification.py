"""Model-free alignment and source selection checks, plus optional local BERT tests."""

import os
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock, patch

import answer_verification as av


def encoding(*offsets):
    return SimpleNamespace(
        offsets=[(0, 0), (0, 1), (0, 0), *offsets, (0, 0)],
        sequence_ids=[None, 0, None, *([1] * len(offsets)), None],
        overflowing=[],
    )


class VerificationTests(unittest.TestCase):
    def test_explicit_abstentions_and_ineligible_inputs_fail_open(self):
        cases = [
            ("Where?", answer, ["somewhere"])
            for answer in [
                "unknown",
                "Not provided.",
                "I don't know.",
                "",
                None,
                "???",
                "x" * 1025,
            ]
        ] + [
            ("Where?", "Office", []),
            ("Where?", "Office", ["one", None]),
            ("Where?", "Office", ["one", " "]),
            ("界" * 107, "Office", ["one"]),
            ("Where?", "Office", "one"),
            ("Where?", "Office", ["one"] * 101),
        ]
        with patch.object(av, "_load") as load:
            for query, answer, passages in cases:
                with self.subTest(query=query, answer=answer):
                    self.assertIsNone(av.verify_answer(query, answer, passages))
            load.assert_not_called()

    def test_null_mass_and_question_separation(self):
        # One legal context span. At a tie, half the probability goes to CLS.
        e = encoding((0, 5))
        answer = Counter(["paris"])
        logits = [0, 10000, 0, 0, 0]
        self.assertAlmostEqual(av._expected_f1("Paris", answer, e, logits, logits), 0.5)
        for value, expected in [(1000, 1), (-1000, 0)]:
            logits[3] = value
            self.assertEqual(
                av._expected_f1("Paris", answer, e, logits, logits), expected
            )
        self.assertIsNone(av._expected_f1("Paris", answer, encoding(), logits, logits))

    def test_span_agreement_not_just_any_answer(self):
        e = encoding((0, 3), (4, 8))
        # The second word has overwhelming model support.
        logits = [0, 0, 0, -1000, 1000, 0]

        def score(answer):
            return av._expected_f1(
                "red Blue", Counter(answer.split()), e, logits, logits
            )

        self.assertAlmostEqual(score("blue"), 1)
        self.assertAlmostEqual(score("blue blue"), 2 / 3)
        self.assertLess(score("red"), 0.01)

    def test_subword_answer_cannot_claim_partial_number(self):
        e = encoding((0, 2), (2, 3))
        logits = [0, 0, 0, 1000, 1, 0]
        self.assertEqual(av._expected_f1("290", Counter(["29"]), e, logits, logits), 0)

    def test_selection_bounds_and_original_passage_indices(self):
        tokenizer = Mock()
        lead = encoding((0, 3))
        later = encoding((4, 9))
        lead.overflowing = [later]
        other = encoding((0, 5))
        tokenizer.encode_batch.return_value = [lead, other]
        docs = ["red", "lime", "car Paris", "Paris"]
        selected = list(av._windows(tokenizer, "Where is my car?", {"paris"}, docs))
        self.assertEqual(selected, [(2, later), (3, other)])
        tokenizer.encode_batch.assert_called_once_with(
            [("Where is my car?", "car Paris"), ("Where is my car?", "Paris")]
        )

    @unittest.skipUnless(os.getenv("AUTOMEM_VERIFIER_MODEL_DIR"), "local BERT model")
    def test_local_qa_model_scores_and_cites_original_index(self):
        texts = ["Tokyo is in Japan.", "London is in England.", "Paris is in France."]
        query = "Where is Paris?"
        support, index = av.verify_answer(query, "France", texts)
        conflict, _ = av.verify_answer(query, "Italy", texts)
        self.assertEqual(index, 2)
        self.assertTrue(0 <= conflict < support <= 1)
        late = ["No reference.", "Blue. " * 120 + "Paris is in France."]
        value, index = av.verify_answer(query, "France", late)
        self.assertEqual(index, 1)
        self.assertTrue(0 < value <= 1)
        self.assertIsNone(av.verify_answer("who " * 75, "Paris", texts))
