"""Contract tests for the frozen selection, shared prompts and paired report."""

import json
import unittest
from unittest.mock import patch

from local_reader import REVISIONS
from rank_capture import fresh, POLICIES
from rank_eval import evaluate, examples
from rank_reader import answer, plan
from rank_report import opportunity, paired, validate
from test_packing_eval import fake_reader


class RankTests(unittest.TestCase):
    def test_default_does_not_decode_or_verify_challenger(self):
        reader = fake_reader()
        inputs = ("When?", ["user: 7pm."])
        with patch("rank_reader.rerank") as check:
            result = answer(reader, *inputs)
            reader.generate.assert_called_once_with(reader.prompt(*inputs))
            check.assert_not_called()
            self.assertEqual(result["decodes"], 1)

    def test_both_drafts_have_identical_passages_and_query(self):
        reader = fake_reader()
        docs = ["user: I went to see the orchestra."]
        query = "When did I see the orchestra?"
        dates = ["2024-06-02T00:00:00+00:00"]
        ids, alt, parts = plan(reader, query, docs, packing="selective", dates=dates)
        self.assertIn("2024-06-02", parts[0])
        self.assertNotEqual(ids, alt)
        for tokens in (ids, alt):
            self.assertTrue(
                reader.tokenizer.decode(tokens[:-1]).endswith(
                    "".join(parts) + "Question: " + query + " Answer:"
                )
            )
        reader.generate.side_effect = ["summer", "June"]
        with patch("rank_reader.rerank", return_value=1) as check:
            result = answer(
                reader, query, docs, packing="selective", dates=dates, rank=True
            )
            check.assert_called_once_with(query, ["summer", "June"], parts)
        self.assertEqual(result["answer"], "June")

    def test_paired_replay_and_reference_isolation(self):
        reader = fake_reader()
        reader.revision = REVISIONS["large"]
        args = (
            reader,
            "Where?",
            {"one": "user: Hello."},
            {"one": "2024-06-01"},
            {arm: ["one"] for arm in ("combined", "default")},
        )
        with patch("rank_eval.rerank", return_value=0) as check:
            pos = evaluate(*args, "7pm", ["one"])
            neg = evaluate(*args, None, [])
            self.assertEqual(check.call_count, 2)
            self.assertEqual(check.call_args_list[0], check.call_args_list[1])
        self.assertEqual(pos["decodes"], 2)
        self.assertEqual(neg["decodes"], 2)
        self.assertNotIn("7pm", json.dumps(pos))
        self.assertFalse(
            neg["results"]["combined"]["modes"]["prior"]["drafts"][0]["correct"]
        )
        self.assertEqual(
            opportunity([pos["results"]["default"]], "prior")["switched"], 0
        )

    def test_reject_invalid_substitution(self):
        reader = fake_reader()
        reader.revision = REVISIONS["large"]
        args = (
            reader,
            "Where?",
            {"one": "user: Hello."},
            {"one": "2024-06-01"},
            {arm: ["one"] for arm in ("combined", "default")},
        )
        row = evaluate(*args, "7pm", ["one"])
        row.update(split="intact")
        validate(row, "large", False)
        row["results"]["default"]["modes"]["prior"]["chosen"] = 1
        with self.assertRaisesRegex(ValueError, "invalid substitution"):
            validate(row, "large", False)

    def test_invalid_source_and_reference(self):
        meta = dict(index=1, split="intact")
        case = (
            "intact",
            {"a": "text"},
            {"a": "2000"},
            None,
            None,
            [("kind", "Who?", ["a"])],
            10,
        )
        item = dict(dataset="intact", query="Who?", lists={a: ["a"] for a in POLICIES})
        record = dict(docs=[["a", "text"]], questions=[item])
        with patch("rank_eval.cases", return_value=[(case, "answer", meta)]):
            self.assertEqual(len(list(examples(None, [json.dumps(record)]))), 1)
            item["query"] = "different"
            with self.assertRaisesRegex(ValueError, "incorrect query"):
                list(examples(None, [json.dumps(record)]))
            record["docs"][0][1] = "other"
            with self.assertRaisesRegex(ValueError, "changed text"):
                list(examples(None, [json.dumps(record)]))

    def test_bootstrap_delta_preserves_direction(self):
        a, b = dict(correct=True, f1=1), dict(correct=False, f1=0)
        result = paired([a, b], [a, a], [range(1), range(1, 2)])
        self.assertEqual(
            (result["wins"], result["losses"], result["delta_f1"]), (1, 0, 0.5)
        )

    def test_previously_seen_gold_excluded_distractor_removed(self):
        rows = [
            dict(
                question_id=str(i),
                question=str(i),
                answer_session_ids=["target"],
                question_type="kind",
            )
            for i in range(3)
        ]
        common = {str(i): str(i) for i in range(12)}
        docs = [
            dict(common, target="old"),
            dict(common, target="new", seen="old"),
            dict(common, target="fresh"),
        ]
        with patch(
            "rank_capture.select",
            return_value=[("k", "date", "past", {"past": "old"}, {}, set())],
        ), patch("rank_capture.abstentions", return_value=[]), patch(
            "rank_capture.history", side_effect=[("date", doc, {}) for doc in docs]
        ):
            selected = fresh(rows)
            intact, filtered = next(selected), next(selected)
        self.assertEqual(intact[0]["question"], "2")
        self.assertEqual(filtered[0]["question"], "1")
        self.assertNotIn("seen", filtered[2])
        self.assertEqual(filtered[-1], 1)
