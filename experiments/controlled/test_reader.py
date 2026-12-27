"""Model-free reader, capture and policy contract tests."""

import io
import json
import unittest
from unittest.mock import Mock

from local_reader import Reader, LIMIT, abstains, passage, score
from reader_replay import ARMS, Capture, check
from reader_score import evaluate, generate, reference_cases, summary
from policies import fixtures
from reader_visibility import contains


def policy_row():
    return {
        arm: dict(
            keys=["a", "b"],
            attempted=False,
            adopted=False,
            status="skipped",
            telemetry=dict(
                inference_count=0,
                verification_count=0,
                retrieval_count=1,
                verified=False,
                initial_status="skipped",
                trigger_reason="covered",
            ),
        )
        for arm in ARMS
    }


class RetrievalTests(unittest.TestCase):
    def test_skip_requires_zero_calls(self):
        row = policy_row()
        check(row)
        row["trigger"]["telemetry"]["inference_count"] = 1
        with self.assertRaisesRegex(RuntimeError, "trigger mismatch"):
            check(row)

    def test_candidate_check_only_for_proposals(self):
        row = policy_row()
        row["reuse"].update(
            attempted=True, adopted=True, keys=["a", "c"], status="supported"
        )
        with self.assertRaisesRegex(RuntimeError, "proposal"):
            check(row)
        row["candidate"]["telemetry"]["verification_count"] = 1
        check(row)
        row["candidate"].update(
            attempted=True, adopted=True, keys=["a", "c"], status="supported"
        )
        with self.assertRaisesRegex(RuntimeError, "verification"):
            check(row)

    def test_capture_is_content_only(self):
        stream = io.StringIO()
        capture = Capture(stream)
        capture.observe(
            [4], [dict(memory=dict(content="text", summary="hidden"), score=1)]
        )
        capture.record("holdout", "who?", {k: dict(keys=[4], hit=True) for k in ARMS})
        capture.flush()
        self.assertNotIn("hidden", stream.getvalue())
        record = json.loads(stream.getvalue())
        self.assertEqual(record["docs"], [[4, "text"]])
        self.assertEqual(set(record["questions"][0]), {"dataset", "query", "lists"})


class ReaderTests(unittest.TestCase):
    def test_token_overlap_preserves_multiplicity_and_numbers(self):
        self.assertEqual(score("The blue!", "blue"), (True, 1))
        self.assertEqual(score("two two cars", "two cars"), (False, 0.8))
        self.assertEqual(score("55", 55), (True, 1))
        self.assertEqual(score("", "blue"), (False, 0))
        self.assertEqual(score("", None), (False, None))
        self.assertEqual(score("unknown.", None), (True, None))
        self.assertFalse(abstains("unknown but probably 15"))

    def test_visibility_uses_whole_words_within_one_passage(self):
        self.assertTrue(contains("Red car", ["The red car!"]))
        self.assertFalse(contains("Red car", ["red", "car"]))
        self.assertFalse(contains("ten", ["tenth"]))

    def test_passage_and_balanced_budget(self):
        self.assertIn(
            "lemon", passage("What fruit is lemon?", "word " * 90 + "lemon", 12)
        )
        reader = Reader.__new__(Reader)
        reader.tokenizer = Mock()
        reader.tokenizer.encode.side_effect = lambda text, **kw: Mock(
            ids=[ord(c) for c in text]
        )
        prompt = reader.prompt("why?", ["z" * 999, "X" * 999])
        self.assertLessEqual(len(prompt), LIMIT)
        self.assertEqual(prompt[-1], 1)
        self.assertEqual(prompt.count(ord("z")), prompt.count(ord("X")))

    def test_no_memory_and_input_deduplication(self):
        reader = Mock()
        reader.prompt.side_effect = lambda q, texts: (q, texts)
        reader.generate.side_effect = lambda ids: "answer" if ids[1] else "unknown"
        answers, n = generate(reader, "Who?", {"a": [1], "b": [1]}, {1: "evidence"})
        self.assertEqual(n, 2)
        self.assertEqual(answers, dict(a="answer", b="answer", no_memory="unknown"))
        self.assertEqual(reader.generate.call_count, 2)

    def test_fails_closed_on_missing_arm_or_mismatched_corpus(self):
        case = next(fixtures())
        label = ["x"] * len(case[5])
        item = dict(dataset=case[0], query=case[5][0][1], lists={})
        trace = dict(docs=[[0, "wrong"]], questions=[item])
        with self.assertRaisesRegex(ValueError, "foreign"):
            next(evaluate(None, case, label, trace))
        trace["docs"] = []
        with self.assertRaisesRegex(ValueError, "arm"):
            next(evaluate(None, case, label, trace))

    def test_short_fact_labels_and_unsupported_counts(self):
        case, labels = next(reference_cases("locomo", None))
        reader = Mock()
        reader.prompt.side_effect = lambda q, texts: bool(texts)
        reader.generate.side_effect = lambda present: "7pm" if present else "unknown"
        trace = dict(
            docs=list(case[1].items()),
            questions=[
                dict(dataset=case[0], query=q, lists={a: [0] for a in ARMS})
                for _, q, _ in case[5]
            ],
        )
        result = summary(list(evaluate(reader, case, labels, trace)))
        self.assertEqual((result["positives"], result["negatives"]), (24, 18))
        self.assertEqual(result["overall"]["no_memory"]["correct_abstentions"], 18)
        self.assertEqual(result["overall"]["default"]["unsupported"], 18)
        self.assertEqual(result["paired"]["no_memory to default"]["wins"], 2)
        self.assertEqual(result["paired"]["no_memory to default"]["losses"], 18)
