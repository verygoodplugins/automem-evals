"""Model-free checks for fixed-list evaluation and single-request reader policies."""

import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from local_reader import Reader
from packing_eval import measure, rate, SOURCES
from packing_report import aggregate, load
from packing_budget import compare_budget
from policies import fixtures
from reader_replay import ARMS
from reader_policy import answer, prepare


def fake_reader():
    reader = Reader.__new__(Reader)
    reader.tokenizer = Mock()
    reader.tokenizer.encode.side_effect = lambda t, **kw: Mock(ids=[ord(c) for c in t])
    reader.tokenizer.decode.side_effect = lambda ids: "".join(map(chr, ids))
    reader.generate = Mock(return_value="7pm")
    return reader


class PolicyTests(unittest.TestCase):
    def test_budget_audit_caps_spend_and_keeps_reference_out_of_selection(self):
        reader = fake_reader()
        examples = ["one two three", "third fourth"]
        present = compare_budget(reader, "Which?", examples, "fourth")
        absent = compare_budget(reader, "Which?", examples, "fifth")
        self.assertLessEqual(present["matched_tokens"], present["previous_tokens"])
        self.assertEqual(present["matched_tokens"], absent["matched_tokens"])
        self.assertEqual(
            (present["matched_visible"], absent["matched_visible"]), (1, 0)
        )

    def test_default_preserves_input_and_does_not_score(self):
        reader = fake_reader()
        inputs = ("Who?", ["Title. Blue.", "Next."])
        with patch("reader_policy.assess_support") as support:
            result = answer(reader, *inputs)
            support.assert_not_called()
        reader.generate.assert_called_once_with(reader.prompt(*inputs))
        self.assertEqual(result["signal"], "unchecked")

    def test_warning_changes_only_instruction_for_weak_lists(self):
        reader = fake_reader()
        inputs = ("When?", ["The answer is Tuesday.", "Another source."])
        for packed in (True, False):
            with patch("reader_policy.assess_support", return_value="weak") as judge:
                plan = prepare(reader, *inputs, check=True, packed=packed)
                judge.assert_called_once_with("When?", plan["passages"])
                self.assertNotEqual(plan["prompt"], plan["warning"])
                self.assertLessEqual(len(plan["warning"]), len(plan["prompt"]))
                tail = "".join(plan["passages"]) + "Question: When? Answer:"
                self.assertTrue(
                    reader.tokenizer.decode(plan["warning"][:-1]).endswith(tail)
                )
                self.assertEqual(
                    answer(reader, *inputs, packed=packed, abstention="warn")["answer"],
                    "7pm",
                )
                reader.generate.assert_called_with(plan["warning"])
                reader.generate.reset_mock()
                self.assertTrue(
                    answer(reader, *inputs, packed=packed, abstention="veto")["vetoed"]
                )
                reader.generate.assert_not_called()
            for status in ("supported", "unscored"):
                with patch("reader_policy.assess_support", return_value=status):
                    q = prepare(reader, *inputs, check=True, packed=packed)
                    self.assertEqual(q["prompt"], q["warning"])

    def test_empty_not_counted_as_abstention(self):
        self.assertFalse(rate("", None)["correct"])
        self.assertFalse(rate("", None)["abstain"])

    def test_unexpected_policy_rejected(self):
        with self.assertRaises(ValueError):
            answer(fake_reader(), "Where?", [], abstention="always")


class ReplayTests(unittest.TestCase):
    def test_aggregate_scores_and_incomplete_data(self):
        case = next(fixtures())
        trace = dict(
            docs=list(case[1].items()),
            questions=[
                dict(dataset=case[0], query=q, lists={a: [0] for a in ARMS})
                for _, q, _ in case[5]
            ],
        )
        reader = fake_reader()
        labels = ["7pm" if gold else None for _, _, gold in case[5]]
        with patch("reader_policy.assess_support", return_value="weak"):
            rows = list(measure(reader, case, labels, trace, random.Random(0)))
        self.assertEqual(len(rows), 42)
        self.assertEqual(rows[0]["decodes"], 3)
        self.assertNotIn("7pm", json.dumps(rows))
        summary = aggregate(rows)
        self.assertEqual(set(summary["sources"]), set(SOURCES))
        default = summary["sources"]["default"]
        packing = default["packing"]
        groups = ("recovered", "displaced", "retained", "in_neither")
        self.assertEqual(sum(packing[key]["n"] for key in groups), 24)
        self.assertEqual(default["warning"]["unsupported"], 18)
        self.assertEqual(default["veto"]["correct_abstentions"], 18)
        self.assertEqual(default["veto"]["vs_baseline"], dict(wins=18, losses=24))
        with tempfile.TemporaryDirectory() as path:
            f = Path(path) / "empty.jsonl"
            f.write_text("")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                load([f], "small")
        trace["docs"][0] = (0, "altered")
        with self.assertRaisesRegex(ValueError, "unexpected evidence"):
            next(measure(reader, case, labels, trace, random.Random(0)))
