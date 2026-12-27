"""Offline checks for the packed-passage support signal and conditional instruction."""

import os
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import reader_abstention as policy


class SupportTests(unittest.TestCase):
    def test_ineligible_input_never_reaches_model(self):
        cases = [
            (None, ["one"]),
            ("", ["one"]),
            ("界" * 107, ["one"]),
            ("\ud800", ["one"]),
            ("When?", "one"),
            ("When?", []),
            ("When?", ["one"] * 11),
            ("When?", ["one", None]),
            ("When?", ["one", " "]),
            ("When?", ["\x00"]),
            ("When?", ["too long" * 3000]),
        ]
        with patch.object(policy, "_qa") as load:
            for query, pieces in cases:
                with self.subTest(query=query):
                    self.assertEqual(policy.assess_support(query, pieces), "unscored")
            load.assert_not_called()

    def test_all_query_forms_preserve_visible_text_and_boundaries(self):
        for question in ("Did it rain?", "In what month?", "List the colors."):
            with self.subTest(question=question):
                qa = Mock(side_effect=[-1.0, 0.1])
                with patch.object(policy, "_qa", return_value=qa):
                    self.assertEqual(
                        policy.assess_support(question, ["one", "two", "three"]),
                        "supported",
                    )
                self.assertEqual(
                    qa.call_args_list,
                    [
                        call(question, "one", excerpt=False),
                        call(question, "two", excerpt=False),
                    ],
                )

    def test_incomplete_view_cannot_force_weak_signal(self):
        for values, expected in (
            ([-2.0, 0.0], "weak"),
            ([-2.0, None], "unscored"),
            ([None, 0.1], "supported"),
        ):
            with self.subTest(values=values):
                with patch.object(policy, "_qa", return_value=Mock(side_effect=values)):
                    self.assertEqual(
                        policy.assess_support("Did it rain?", ["first", "last"]),
                        expected,
                    )

    def test_model_failure_is_visible(self):
        with patch.object(policy, "_qa", side_effect=RuntimeError("unavailable")):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                policy.assess_support("Did it rain?", ["one"])
        with patch.object(policy, "_qa", return_value=Mock(return_value=float("nan"))):
            with self.assertRaisesRegex(RuntimeError, "nonfinite"):
                policy.assess_support("Did it rain?", ["one"])

    @unittest.skipUnless(os.getenv("READER_MODEL_DIR"), "local reader tokenizer")
    def test_warning_fits_original_prefix_budget(self):
        from local_reader import Reader
        from tokenizers import Tokenizer

        reader = Reader.__new__(Reader)
        reader.tokenizer = Tokenizer.from_file(
            str(Path(os.environ["READER_MODEL_DIR"]) / "tokenizer.json")
        )
        prefix, _, _ = reader.pack("What color?", ["red"])
        replacement = reader.tokenizer.encode(
            policy.WEAK_PREFIX, add_special_tokens=False
        ).ids
        self.assertTrue(policy.WEAK_PREFIX.endswith("Context:"))
        self.assertIn("unknown", policy.WEAK_PREFIX)
        self.assertLessEqual(len(replacement), len(prefix))

    @unittest.skipUnless(os.getenv("AUTOMEM_EVIDENCE_MODEL_DIR"), "local QA model")
    def test_real_model_scores_visible_passage_and_declines_overflow(self):
        self.assertEqual(
            policy.assess_support("Where is Paris?", ["Paris is in France."]),
            "supported",
        )
        self.assertEqual(
            policy.assess_support("Where is Paris?", ["Paris " * 500]), "unscored"
        )
