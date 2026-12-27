"""Standard library checks for the experimental harness."""

import unittest
from unittest.mock import Mock

from fixture import CUTOFF, QUERIES
from lifecycle import action_score, compound_trial, dependency_trial, exact_id, valid
from live import recall, raw_rank
from longmemeval import select
from matrix import summarize
from metrics import chunks, fuse, gates, graph_rank, paired
from stack import mature


class Controls(unittest.TestCase):
    def test_exact_paired(self):
        a = dict.fromkeys(range(6), False)
        b = dict.fromkeys(range(6), True)
        self.assertEqual(paired(a, b)["p"], 0.03125)
        self.assertEqual(paired(a, b)["ci95"], [1, 1])
        self.assertEqual(paired(b, b)["p"], 1)
        self.assertEqual(paired(b, a)["losses"], 6)
        for invalid in [{}, {1: True}, dict.fromkeys(range(6), None)]:
            with self.assertRaises(ValueError):
                paired(a, invalid)

    def test_shared_results_win_fusion_without_duplicate_votes(self):
        order = fuse(
            ["x", "x", "y"],
            ["z", "y"],
            {"x": 1, "y": 0.2, "z": 0.7},
            dict.fromkeys("xyz", ""),
            3,
        )
        self.assertEqual(order, ["y", "x", "z"])

    def test_raw_cosine_normalizes(self):
        self.assertEqual(
            list(
                raw_rank(
                    "q",
                    {"a": "a", "b": "b"},
                    {"q": [1, 0], "a": [4, 4], "b": [1, 0]}.get,
                )
            ),
            ["b", "a"],
        )

    def test_empty_gate_and_paraphrase_margin(self):
        self.assertFalse(any(gates("absent", {}, {}).values()))
        self.assertEqual(
            gates("tea", {"a": 0.4, "b": 0.39}, {"a": "tea", "b": "coffee"})["margin"],
            [],
        )

    def test_graph_never_introduces_foreign_neighbor(self):
        for policy in ("typed", "degree", "selective", "ppr"):
            order = graph_rank(
                "linked", {"a": 0.5, "b": 0.4}, [("a", "outside", "PART_OF")], policy
            )
            self.assertEqual(set(order), {"a", "b"})

    def test_windows(self):
        self.assertEqual(chunks("1 2 3 4 5", "window", 3, 1), ["1 2 3", "3 4 5"])
        self.assertEqual(chunks("A. B!", "sentence"), ["A.", "B!"])
        with self.assertRaises(ValueError):
            chunks("", "window", 3, 3)

    def test_empty_retrieval_only_passes_negatives(self):
        result = summarize({i: [] for i in range(len(QUERIES))})
        self.assertEqual(result["negative"]["passed"], 8)
        self.assertEqual(result["linked"]["passed"], 0)

    def test_explicit_identifier(self):
        self.assertTrue(exact_id("Zu\u0308rich", "Zürich city"))
        self.assertFalse(exact_id("TKT-100", "also TKT-1000"))
        self.assertFalse(exact_id("TKT-100", "also TKT-100-12"))

    def test_partial_updates(self):
        self.assertEqual(compound_trial(), {"whole": 0, "atomic": 3, "selective": 3})

    def test_provenance(self):
        self.assertFalse(valid("a", {"a": [("a",)]}, set()))
        self.assertFalse(valid("missing", {}, set()))
        data = dependency_trial()
        self.assertGreater(data["recursive"]["suppressed"], 0)
        self.assertEqual(data["verify"]["stale"], 0)
        self.assertLess(data["verify"]["checks"], data["read-time"]["checks"])

    def test_both_worlds_required(self):
        example = dict(
            target=1, returned=[1], fact="A", read="A", call="A", expected_call="A"
        )
        b = dict(example, expected_call="B")
        self.assertEqual(action_score([[example, b]])["action"], 0)
        with self.assertRaises(ValueError):
            action_score([[example, example]])

    def test_cutoff_filter_and_block_completeness(self):
        rows = [
            dict(
                question_type=str(i),
                question_id=str(i),
                question="why",
                question_date="2023/01/02 (Mon) 00:00",
                haystack_session_ids=["a", "b"],
                haystack_dates=["2023/01/01 (Sun) 00:00", "2023/01/03 (Tue) 00:00"],
                answer_session_ids=["a"],
                haystack_sessions=[[dict(role="user", content="first")], []],
            )
            for i in range(6)
        ]
        self.assertTrue(all(list(r[3]) == ["a"] for r in select(rows, 1)))
        rows[0]["answer_session_ids"] = ["b"]
        with self.assertRaises(ValueError):
            list(select(rows, 1))

    def test_clock_acknowledgment(self):
        queue = dict(
            pending=0,
            inflight=0,
            queue_depth=0,
            failed=0,
            processed=2,
            status="running",
        )
        call = Mock(
            side_effect=[
                dict(embedding=queue, enrichment=queue, sync_status="synced"),
                {"consolidation": {"success": True}},
            ]
        )
        with self.assertRaisesRegex(RuntimeError, "clock"):
            mature(call, "matured", CUTOFF)
        self.assertEqual(mature(None, "cold", CUTOFF), {})

    def test_leakage_and_overflow_fail_closed(self):
        for rows in [
            [dict(id="foreign")],
            [dict(id="ok", relations=[dict(memory=dict(id="old", content="stale"))])],
            [{}, {}],
        ]:
            call = Mock(
                return_value=dict(results=rows, score_weights=dict(relevance=0))
            )
            with self.assertRaises(RuntimeError):
                recall(call, lambda q: [1], "q", {"key": "ok"}, "lab", CUTOFF, 1)


class ToolScoring(unittest.TestCase):
    def test_strict_call_matching(self):
        from mem2act import action

        gold = {"name": "book", "arguments": {"seats": 1}}
        self.assertEqual(action(gold, gold)["exact"], 1)
        self.assertEqual(
            action(dict(gold, arguments={"seats": True}), gold)["exact"], 0
        )
        self.assertEqual(action(dict(gold, name="pay"), gold)["correct"], 0)
        self.assertEqual(action(None, gold)["malformed"], 1)


class ReceiptTests(unittest.TestCase):
    def test_census(self):
        from analyze import census

        result = census(
            [
                dict(metadata=dict(was_summarized=True)),
                dict(archived=True, t_invalid="2024"),
            ],
            [{"type": "PART_OF"}],
        )
        self.assertEqual(
            result,
            dict(
                memories=2,
                summarized=1,
                archived=1,
                invalidated=1,
                edge_types={"PART_OF": 1},
            ),
        )

    def test_diagnose_and_repeat(self):
        from analyze import analyze, cause

        trace = dict(
            write_drop=False,
            gold=[1],
            current=[2],
            history=[],
            expanded=True,
            expansion_off=[1],
        )
        self.assertEqual(cause(trace), "graph_noise")
        self.assertEqual(cause(dict(trace, history=[1])), "invalidation_hiding")
        row = dict(
            block="test",
            id="x",
            type="temporal",
            trace=trace,
            raw=True,
            automem=False,
            fused=True,
            repeats=[dict(raw=True, automem=False)] * 2,
        )
        stats = analyze([row])["overall"]
        self.assertEqual(stats["stable_causes"], {"graph_noise": 1})
        self.assertEqual(stats["recovered"], 1)
        with self.assertRaises(ValueError):
            analyze([row, dict(row, block="other")])
        with self.assertRaises(ValueError):
            analyze([dict(row, repeats=[])])


if __name__ == "__main__":
    unittest.main()
