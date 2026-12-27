"""Offline regression controls for the chronological product adapters."""

import tempfile
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from experiments.local_pilot.clock import Event
from experiments.local_pilot.historical.benchmark import checked
from experiments.local_pilot.historical.cohort import assemble
from experiments.local_pilot.historical.packet_diff import describe, source_coverage
from experiments.local_pilot.historical.replay import (
    POLICIES,
    Vectors,
    omit_identical,
    prefetched,
    properties,
    read_edges,
    schedule,
    store_id,
)

DAY = "2026-03-03T00:00:00+00:00"
BEFORE = "2026-02-01T10:00:00+00:00"
AFTER = "2026-03-25T10:00:00+00:00"


def event(mid, when=BEFORE, sequence=0):
    return {
        "kind": "create",
        "sequence": sequence,
        "available_at": when,
        "payload": {"id": mid, "content": "Original body."},
    }


def node(mid, when=BEFORE):
    return {
        "id": mid,
        "labels": ["Memory"],
        "properties": {
            "id": mid,
            "timestamp": when,
            "content": "Snapshot body.",
            "importance": 0.8,
        },
    }


class TestTimeline(unittest.TestCase):
    def setUp(self):
        self.log = {
            "start": BEFORE,
            "end": AFTER,
            "events": [event("a")],
            "event_metadata": {},
        }
        self.archive = {
            "timestamp": "20260301_093012",
            "nodes": [node("a"), node("b"), node("c", AFTER)],
            "relationships": [
                {
                    "type": "RELATES_TO",
                    "source_id": "b",
                    "target_id": "a",
                    "properties": {"strength": 0.5},
                }
            ],
        }

    def test_backup_cannot_overwrite_or_backdate(self):
        self.archive["nodes"][1]["properties"]["last_accessed"] = "2026-02-08T11:00:00Z"
        mixed = assemble(self.log, self.archive, add=1)
        self.assertEqual(len(self.log["events"]), 1)
        self.assertEqual(mixed["events"][0], event("a"))
        additions = mixed["events"][1:]
        self.assertEqual([r["kind"] for r in additions], ["create", "access", "link"])
        self.assertEqual(additions[0]["payload"]["id"], "b")
        self.assertEqual(additions[0]["timestamp"], BEFORE)
        self.assertEqual({row["available_at"] for row in additions}, {DAY})
        self.assertEqual(len({r["sequence"] for r in additions}), 3)
        with self.assertRaises(RuntimeError):
            assemble(self.log, self.archive, add=2)

    def test_future_collision_rejected(self):
        self.log["events"].append(event("b", AFTER, 1))
        with self.assertRaisesRegex(RuntimeError, "collides"):
            assemble(self.log, self.archive, add=1)

    def test_supplement_does_not_change_with_archive_order(self):
        self.archive["nodes"].append(node("d"))
        before = assemble(self.log, self.archive, add=1)
        self.archive["nodes"].reverse()
        self.assertEqual(before, assemble(self.log, self.archive, add=1))

    def test_probe_never_gets_reference_and_wins_same_time_tie(self):
        sample = {
            "clock": BEFORE,
            "cases": [
                {
                    "tool_args": {"query": "example"},
                    "intent_before_call": "private",
                    "review_only": {"gold": "a"},
                }
            ],
        }
        _, _, events = schedule(self.log, [sample])
        first = min(events, key=lambda e: e.sequence)
        self.assertEqual(first.kind, "probe")
        self.assertEqual(first.payload, {"index": 0, "args": {"query": "example"}})
        self.log["events"][0]["sequence"] = -1
        with self.assertRaises(RuntimeError):
            schedule(self.log, [sample])

    def test_revision_and_access_are_available_in_order(self):
        first = Event(**event("a"))
        row = properties(first, {"tags": ["orchard"]}, None)
        edited = properties(
            Event(DAY, 1, "edit", {"id": "a", "content": "Revised."}), {}, row
        )
        self.assertEqual(row["content"], "Original body.")
        self.assertEqual(edited["content"], "Revised.")
        self.assertEqual(edited["tags"], row["tags"])
        self.assertEqual(edited["last_accessed"], BEFORE)
        read = properties(Event(AFTER, 2, "access", {"id": "a"}), {}, edited)
        self.assertEqual(read["last_accessed"], AFTER)
        self.assertEqual(read["updated_at"], DAY)
        with self.assertRaisesRegex(RuntimeError, "future"):
            properties(first, {"updated_at": AFTER}, None)


class TestRenderedChanges(unittest.TestCase):
    def packet(self, ids, *, relation="", omitted=0, score=1):
        return {
            0: {
                "content": [{"text": f"1. Detail{relation}\n   ID: {ids[0]}"}],
                "structuredContent": {
                    "results": [{"memory_id": k, "final_score": score} for k in ids],
                    "truncation": {"omitted_results": omitted},
                },
            }
        }

    def test_decoration_requires_identical_rows(self):
        first = self.packet("abcd")
        more = self.packet("abcd", relation=" relations=4")
        stats = describe(first, more)
        self.assertEqual(stats["relation_count_only"], 1)
        self.assertEqual(stats["ranks_changed"], 0)
        changed = self.packet("abcd", relation=" relations=4", score=0.4)
        stats = describe(first, changed)
        self.assertEqual(stats["relation_count_only"], 0)
        self.assertEqual(stats["score_changed_at_same_rank_and_id"], 1)

    def test_prior_slots_exclude_missing_future_and_same_time_sources(self):
        events = [event("early"), event("same", DAY), event("late", AFTER)]
        past = [
            store_id(k) for k in ("early", "same", "late", "other", "early", "early")
        ]
        stats = source_coverage(
            events, [{"clock": DAY}], {"0": {"ids": past}}, self.packet([past[0]])
        )
        self.assertEqual(
            stats, {"slots": 5, "absent": 1, "late": 2, "present": 2, "shared": 1}
        )
        with self.assertRaises(RuntimeError):
            source_coverage(events + [{"kind": "delete"}], [], {}, {})

    def test_shorter_list_requires_identical_prefix_and_an_equal_original_total(self):
        first = self.packet("abcdefgh", omitted=2)
        stats = describe(first, self.packet("abcdef", omitted=4))
        self.assertEqual(stats["budget_prefix_only"], 1)
        self.assertEqual(stats["top_five_changed"], 0)
        self.assertEqual(stats["changed_shared_prefix"], 0)
        self.assertEqual(
            describe(first, self.packet("abcdef", omitted=2))["budget_prefix_only"], 0
        )
        changed = describe(first, self.packet("abcfed", omitted=4))
        self.assertEqual(changed["budget_prefix_only"], 0)
        self.assertEqual(changed["changed_shared_prefix"], 1)
        self.assertEqual(changed["top_five_changed"], 1)
        with self.assertRaises(RuntimeError):
            describe(first, {})


class TestStorage(unittest.TestCase):
    def test_vectors_bound_to_source_operation_model_and_corpus(self):
        enc = SimpleNamespace(
            config={"encoder": "test"}, document=Mock(return_value=[1.0] + [0.0] * 383)
        )
        with tempfile.TemporaryDirectory() as root:
            file = Path(root) / "features"
            with closing(Vectors(file, enc, "authorized", True)) as db:
                vector = db.document("first")
            with closing(Vectors(file, enc, "authorized", False)) as db:
                self.assertEqual(db.document("first"), vector)
                db.check_point("first", vector)
                with self.assertRaises(RuntimeError):
                    db.check_point("first", vector[::-1])
                with self.assertRaises(RuntimeError):
                    db.query("first")
                with self.assertRaises(RuntimeError):
                    db.document("edit")
            for scope, model in [("different", "test"), ("authorized", "other")]:
                enc.config["encoder"] = model
                with (
                    closing(Vectors(file, enc, scope, False)) as db,
                    self.assertRaises(RuntimeError),
                ):
                    db.document("first")
            enc.document.assert_called_once()

    def test_equal_writes_require_exact_identity_and_matching_payload(self):
        def op(k, v):
            return SimpleNamespace(
                set_payload=SimpleNamespace(points=[k], payload={"relevance_score": v})
            )

        scorer = SimpleNamespace(
            writes=[{"id": "a", "score": 0.25}, {"id": "b", "score": 0.5}],
            vector_store=SimpleNamespace(writes=[op("a", 0.25), op("b", 0.5)]),
        )
        omit_identical(scorer, {"a": 0.25, "b": 0.500000001})
        self.assertEqual(scorer.writes, [{"id": "b", "score": 0.5}])
        self.assertEqual(scorer.vector_store.writes, [op("b", 0.5)])
        scorer.vector_store.writes = [op("a", 0.5)]
        with self.assertRaises(RuntimeError):
            omit_identical(scorer, {"b": 0.5})

    def test_prefetch_counts_both_directions_and_parallel_edges(self):
        class Reference:
            def _query_graph(self, query, params):
                return [["a"], ["b"], ["c"]]

        scorer = prefetched(Reference)()
        scorer.graph = Mock()
        scorer.graph.query.return_value.result_set = [["b", "a"], ["a", "b"]]
        scorer._query_graph("ORDER BY m.timestamp, m.id")

        def count(a, b):
            return scorer._query_graph("RETURN COUNT(r) as count", {"id1": a, "id2": b})

        self.assertEqual(count("a", "b"), [[2]])
        self.assertEqual(count("c", "a"), [[0]])
        with self.assertRaises(RuntimeError):
            count("d", "a")

    def test_edge_verification_covers_rows_after_server_cap(self):
        graph = Mock()

        def result(query, params=None):
            if "count(r)" in query:
                return SimpleNamespace(result_set=[[10501]])
            if "cluster_size" in query:
                return SimpleNamespace(result_set=[["meta", 1]])
            edges = [
                [i, "a", str(i), "LINK"]
                if i < 10500
                else [i, "meta", "a", "SUMMARIZES"]
                for i in range(params["lower"], params["upper"])
            ]
            return SimpleNamespace(result_set=edges[:10000])

        graph.query.side_effect = result
        expected = {("a", "10499", "LINK")}
        self.assertEqual(len(read_edges(graph, {"a"}, expected)), 10501)
        with self.assertRaisesRegex(RuntimeError, "missing directed"):
            read_edges(graph, {"a"}, {("a", "10500", "LINK")})
        with self.assertRaisesRegex(RuntimeError, "summary lost"):
            read_edges(graph, set(), expected)

    def test_report_rejects_missed_jobs_or_unfrozen_inputs(self):
        obs = [
            {
                "index": i,
                "seconds": 0.1,
                **dict.fromkeys(
                    (
                        "available",
                        "bytes",
                        "clipped",
                        "previews",
                        "duplicate_ids",
                        "repeated_previews",
                        "outside_tag_scope",
                        "ranks",
                        "evidence",
                        "visible",
                        "tokens",
                    ),
                    0,
                ),
            }
            for i in range(50)
        ]
        stats = {
            "events": {"create": 5000, "probe": 50},
            "jobs": {"decay": 365},
            "duration_days": 365,
            "scores": 5000,
            "affected": {
                "scored": 100,
                "upserts": 5000,
                "searches": 40,
                "edges": 10501,
                "verified_explicit_links": 10450,
                "verified_source_vectors": 5000,
            },
            "paid_usd": 0,
            "generative_requests": 0,
            "encoder": {},
            "skip_equal": True,
            "cache": {"document_hits": 5000, "query_hits": 40},
            "last_year": {"events": {}, "jobs": {"decay": 365}},
        }
        records = {
            k: {
                **dict.fromkeys(
                    (
                        "input_digest",
                        "start",
                        "end",
                        "model",
                        "product",
                        "mcp",
                        "images",
                    ),
                    "fixture",
                ),
                "stats": dict(deepcopy(stats), arm=k, rate=v, score_trace=k),
                "observations": deepcopy(obs),
            }
            for k, v in POLICIES.items()
        }
        self.assertEqual(
            checked(records, 5000)["differences"]["stock_to_fast"]["visible"], 0
        )
        for key, value in [
            ("encoder", {"doc_encodes": 1}),
            ("jobs", {}),
            ("rate", 1),
            ("paid_usd", 1),
        ]:
            copy = deepcopy(records)
            copy["fast"]["stats"][key] = value
            with self.assertRaises(RuntimeError):
                checked(copy, 5000)
