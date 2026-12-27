"""Public controls for private checkpoint admission, paired expiry and evidence scoring."""

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from experiments.local_pilot.historical.cohort import boundary
from experiments.local_pilot.historical.events import (
    fetched_source,
    probe_key,
    reconstruct,
)
from experiments.local_pilot.historical.field_inputs import (
    checkpoint,
    requested,
    select,
)
from experiments.local_pilot.historical.field_policy import candidate, checks, plan
from experiments.local_pilot.historical.field_report import (
    delta,
    match_body,
    missing_reason,
    original_gate,
    prior_coverage,
    reuse,
    review_form,
    revisions,
    verify_day,
)
from experiments.local_pilot.historical.field_run import (
    dated_cases,
    verify_overlay,
    visible_actions,
)
from experiments.local_pilot.historical.replay import Replay
from experiments.local_pilot.historical.sample import utc
from experiments.local_pilot.test_events import START, A, B, C, database, ok, put, store

NOW = utc(START)
DAY = timedelta(days=1)


def fetched(**other):
    row = {
        "memory_id": B,
        "content": "Unabridged text",
        "created_at": START - 10,
        "updated_at": START - 4,
        **other,
    }
    return ok(mode="id_fetch", results=[row])


def fixture():
    history = {"events": [], "event_metadata": {}}
    for i, mid in enumerate((A, B)):
        t = NOW + i * DAY
        body = (
            "Daily context briefing for Orchard. Today, walk the garden path. "
            "Calibrate the sprinklers and check the water pressure gauge by the stone wall."
        )
        history["events"].append(
            {
                "kind": "create",
                "sequence": i,
                "available_at": t.isoformat(),
                "payload": {"id": mid, "content": body},
            }
        )
        history["event_metadata"][str(i)] = {
            "origin": "structured",
            "metadata": {"type": "daily-context", "date": t.date().isoformat()},
        }
    return history


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.db = database()
        self.addCleanup(self.db.close)

    def test_strict_direct_only(self):
        self.assertIsNotNone(fetched_source(fetched(), B, NOW))
        for item in (
            fetched(content_truncated=True),
            fetched(content="cut…"),
            fetched(content_chars=500),
            fetched(content="[redacted]"),
            fetched(updated_at=START + 1),
            fetched(memory_id=A),
            fetched(archived=True),
        ):
            self.assertIsNone(fetched_source(item, B, NOW))
        item = fetched()
        item["structuredContent"]["mode"] = "ranked"
        self.assertIsNone(fetched_source(item, B, NOW))

    def test_direct_never_overwrites_or_uses_probe(self):
        store(self.db)
        args = {"memory_id": B}
        put(self.db, "recall_memory", args, fetched(), 8)
        put(self.db, "recall_memory", args, fetched(content="later"), 10)
        put(self.db, "recall_memory", {"memory_id": A}, fetched(memory_id=A), 12)
        put(
            self.db,
            "recall_memory",
            {"memory_id": C},
            fetched(memory_id=C),
            14,
            session="sealed",
        )
        base = reconstruct(self.db, {"sealed"}, set())
        self.assertEqual(base["counts"]["create"], 1)
        h = reconstruct(self.db, {"sealed"}, {probe_key(START + 7, args)}, full_fetches=True)
        creates = [e for e in h["events"] if e["kind"] == "create"]
        self.assertEqual([e["payload"]["id"] for e in creates], [A, B])
        self.assertEqual(creates[1]["available_at"], utc(START + 10).isoformat())
        self.assertEqual(creates[1]["payload"]["content"], "later")
        self.assertEqual(h["coverage"]["origins"]["full_fetch"], 1)

    def test_archive_enables_later_edits_only(self):
        store(self.db)
        graph = {
            "timestamp": NOW.strftime("%Y%m%d_%H%M%S"),
            "nodes": [
                {
                    "id": "local",
                    "labels": ["Memory"],
                    "properties": {
                        "id": B,
                        "content": "Snapshot body",
                        "timestamp": NOW.isoformat(),
                    },
                }
            ],
            "relationships": [],
        }
        for t in (60, 4 * 86400):
            put(
                self.db,
                "update_memory",
                {"memory_id": B, "content": "Revision"},
                ok(memory_id=B),
                t,
            )
        h = reconstruct(self.db, set(), set(), archive=graph)
        self.assertEqual(h["counts"], {"create": 2, "edit": 1})
        self.assertEqual(h["coverage"]["omissions"]["edit_unknown_source"], 1)
        self.assertEqual(h["events"][1]["available_at"], boundary(graph).isoformat())
        self.assertEqual([e["sequence"] for e in h["events"]], [0, 1, 2])

    def test_latest_checkpoint_precedes_probe_strictly(self):
        stamps = {"a": (NOW,), "b": (NOW + DAY,), "c": (NOW + DAY,)}
        self.assertIsNone(checkpoint(NOW.isoformat(), stamps))
        self.assertEqual(checkpoint((NOW + DAY).isoformat(), stamps), "a")
        self.assertEqual(checkpoint((NOW + 2 * DAY).isoformat(), stamps), "c")

    def test_sampling_without_outcomes(self):
        self.assertTrue(requested({"tags": ["daily-context"]}))
        self.assertFalse(requested({"query": "briefing", "state_mode": "history"}))
        self.assertFalse(requested({"query": "unrelated"}))
        pool = [
            (group, (NOW + n * DAY).isoformat(), {"query": "briefing"})
            for n, group in ((0, "a"), (0, "b"), (1, "a"), (2, "c"))
        ]
        rows = select(pool)
        self.assertEqual(rows, select(list(reversed(pool))))
        self.assertEqual(len({r["group"] for r in rows}), len(rows))
        self.assertEqual(len({r["clock"] for r in rows}), len(rows))

    def test_unavailable_records_never_score_as_recovered(self):
        base = [{"clock": NOW.isoformat()}]
        original = {0: {"ids": [A, A, B, C]}}
        maps = {"expanded": {A: NOW - DAY, B: NOW}}
        result = prior_coverage([0], base, original, {0: {"ids": [A]}}, maps)
        self.assertEqual(result["expanded"], 2)
        self.assertEqual(result["recovered"], 1)
        with self.assertRaises(RuntimeError):
            prior_coverage([0], base, original, {0: {"ids": [B]}}, maps)

    def test_missing_slots_use_only_a_post_replay_inventory(self):
        snapshots = {
            "a": (NOW - DAY * 2, None, None, {A}),
            "b": (NOW - DAY, None, None, {B}),
            "c": (NOW, None, None, {C}),
        }
        self.assertEqual(missing_reason(A, NOW, snapshots, {}), "absent_from_newer_checkpoint")
        self.assertEqual(missing_reason(B, NOW, snapshots, {}), "checkpoint_not_admitted")
        self.assertEqual(missing_reason(C, NOW, snapshots, {C: NOW}), "checkpoint_too_late")
        self.assertEqual(missing_reason(C, NOW, {}, {C: NOW}), "log_too_late")
        self.assertEqual(missing_reason(C, NOW, {}, {C: NOW - DAY}), "prior_log_not_admitted")
        self.assertEqual(missing_reason(C, NOW, {}, {}), "unobserved")

    def test_only_the_visible_revision_is_compared(self):
        h = fixture()
        h["events"].append(
            {
                "kind": "edit",
                "sequence": 2,
                "available_at": (NOW + DAY).isoformat(),
                "payload": {"id": A, "content": "Corrected version."},
            }
        )
        versions = revisions(h)
        self.assertEqual(match_body(versions, A, NOW, "Daily"), "no_prior_version")
        self.assertEqual(match_body(versions, A, NOW + DAY, "Daily context…"), "visible_prefix")
        self.assertEqual(match_body(versions, A, NOW + DAY, "garden path."), "visible_excerpt")
        self.assertEqual(match_body(versions, A, NOW + DAY, "Corrected version."), "text_unmatched")
        self.assertEqual(match_body(versions, A, NOW + 2 * DAY, "Corrected version."), "full_text")
        self.assertEqual(match_body(versions, A, NOW + 2 * DAY, "garden path."), "text_unmatched")

    def test_both_review_orders_exclude_labels_and_unchanged_controls(self):
        row = {
            "split": "development",
            "clock": NOW.isoformat(),
            "cases": [{"tool_args": {"query": "test"}}],
        }

        def packet(word):
            return {
                "observation": {"visible": word},
                "packet": {"content": [{"text": word}]},
            }

        pairs = {
            0: {"baseline": packet("first"), "selective": packet("second")},
            1: {"baseline": packet("same"), "selective": packet("same")},
        }
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(review_form([row, row], pairs, root), 1)
            data = (root / "review.json").read_text()
            self.assertNotIn("baseline", data)
            self.assertNotIn("selective", data)
            self.assertEqual(sorted(r["A"] for r in json.loads(data)), ["first", "second"])


class ExpiryTests(unittest.TestCase):
    def test_known_day_checks_bounds_and_returned_rows(self):
        start = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + DAY - timedelta(microseconds=1)
        args = {"start": start.isoformat(), "end": end.isoformat()}
        day = start.date().isoformat()
        verify_day(args, [{"created_at": t.isoformat()} for t in (start, end)], day)
        with self.assertRaises(RuntimeError):
            verify_day(args, [], (start + DAY).date().isoformat())
        with self.assertRaises(RuntimeError):
            verify_day(args, [{"created_at": (start + DAY).isoformat()}], day)

    def test_dated_control_adds_only_the_writer_day_without_future_information(self):
        h = fixture()
        args = {"query": "Orchard review", "limit": 5, "state_mode": "history"}
        request = {
            "target": A,
            "clock": (NOW + 10 * DAY).isoformat(),
            "split": "challenge",
            "mode": "history",
            "cases": [{"tool_args": args, "intent_before_call": None}],
        }
        original, dated = dated_cases([request], h)
        self.assertEqual(original, request)
        start = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
        self.assertEqual(
            dated["cases"][0]["tool_args"],
            {
                **args,
                "start": start.isoformat(),
                "end": (start + DAY - timedelta(microseconds=1)).isoformat(),
            },
        )
        self.assertNotIn("start", args)
        args["time_query"] = "last week"
        with self.assertRaises(RuntimeError):
            dated_cases([request], h)

    def test_partial_restore_or_changed_text_fails_verification(self):
        body = {"content": "Orchard", "last_accessed": NOW.isoformat()}
        engine = SimpleNamespace(sources={A: body}, graph=Mock(), client=Mock())
        payload = dict(body, t_invalid=None)
        point = SimpleNamespace(id=A, payload=payload)
        engine.graph.query.return_value.result_set = [[A, None, "Orchard", NOW.isoformat()]]
        engine.client.retrieve.return_value = [point]
        verify_overlay(engine, {A: None})
        for field in ("t_invalid", "content", "last_accessed"):
            point.payload = {**payload, field: "changed"}
            with self.assertRaises(RuntimeError):
                verify_overlay(engine, {A: None})
        engine.client.retrieve.return_value = []
        with self.assertRaises(RuntimeError):
            verify_overlay(engine, {A: None})

    def test_store_verification_rejects_an_incomplete_last_page(self):
        engine = SimpleNamespace(sync=Mock(), graph=Mock())

        def result(query, params=None):
            if params is None:
                return SimpleNamespace(result_set=[[10501]])
            return SimpleNamespace(
                result_set=[
                    [str(i), None, "text", None, None]
                    for i in range(params["start"], min(10000, params["end"]))
                ]
            )

        engine.graph.query.side_effect = result
        with self.assertRaisesRegex(RuntimeError, "incomplete source page"):
            Replay.verify(engine)
        self.assertEqual(engine.graph.query.call_count, 7)

    def test_gate_requires_independent_metadata(self):
        h = fixture()
        event = h["events"][0]
        meta = h["event_metadata"]["0"]
        self.assertEqual(candidate(event, meta), "orchard")
        self.assertEqual(original_gate(event, meta), "unknown_format")
        for bad in (
            {"origin": "full_fetch"},
            {"origin": "archive_at_cutoff"},
            {"metadata": {}},
            {"metadata": {"type": "daily-context", "date": "2001-01-01"}},
        ):
            self.assertIsNone(candidate(event, {**meta, **bad}))
        event["payload"]["t_invalid"] = NOW.isoformat()
        self.assertIsNone(candidate(event, meta))
        self.assertEqual(list(checks(h)), [B])

    def test_delay_successor_and_retain_cues(self):
        h = fixture()
        self.assertEqual(plan(h, "selective", NOW + 7 * DAY)[0], {})
        self.assertEqual(set(plan(h, "selective", NOW + 10 * DAY)[0]), {A})
        self.assertEqual(set(plan(h, "week", NOW + 10 * DAY)[0]), {A, B})
        self.assertEqual(set(plan(h, "day", NOW + 2 * DAY)[0]), {A})
        for cue in ("decision", "no longer", "completed", "prefer", "not", "remember"):
            copy = fixture()
            copy["events"][0]["payload"]["content"] += " " + cue
            self.assertFalse(plan(copy, "selective", NOW + 10 * DAY)[0])

    def test_not_a_successor_before_deadline(self):
        for days in (0, 7, 9):
            h = fixture()
            stamp = NOW + days * DAY
            h["events"][1]["available_at"] = stamp.isoformat()
            h["event_metadata"]["1"]["metadata"]["date"] = stamp.date().isoformat()
            self.assertFalse(plan(h, "selective", NOW + 14 * DAY)[0])
        h = fixture()
        row = h["events"][1]["payload"]
        row["content"] = row["content"].replace("Orchard", "Garden")
        self.assertFalse(plan(h, "selective", NOW + 14 * DAY)[0])

    def test_edit_cancels_expiry_and_restores_eligibility(self):
        h = fixture()
        h["events"].append(
            {
                "kind": "edit",
                "available_at": (NOW + 3 * DAY).isoformat(),
                "payload": {"id": A},
            }
        )
        self.assertFalse(plan(h, "selective", NOW + 14 * DAY)[0])
        engine = SimpleNamespace(sources={A: {}})
        actions = {A: NOW.isoformat()}
        self.assertFalse(visible_actions(engine, actions, NOW, {}))
        self.assertEqual(visible_actions(engine, actions, NOW + DAY, {}), actions)
        self.assertFalse(visible_actions(engine, actions, NOW + DAY, {A: NOW}))
        engine.sources[A]["t_invalid"] = NOW.isoformat()
        with self.assertRaises(RuntimeError):
            visible_actions(engine, actions, NOW + DAY, {})

    def test_no_question_omits_reader_metrics(self):
        x = {
            "ids": [A],
            "reader": {"quote": "word"},
            "visible_digest": "x",
            "spans": ["word"],
        }
        y = {"ids": [], "reader": {"quote": ""}, "visible_digest": "y", "spans": []}
        self.assertNotIn("quote_lost", delta(x, y, ""))
        self.assertEqual(delta(x, y, "word")["prior_quote_absent"], 1)

    def test_inferred_evidence_is_separate_from_fetch(self):
        h = fixture()
        for i, origin in enumerate(("direct_id", "ranked_return", "ranked_return"), 2):
            h["events"].append(
                {
                    "kind": "access",
                    "sequence": i,
                    "payload": {"id": A},
                    "available_at": (NOW + i * DAY).isoformat(),
                }
            )
            h["event_metadata"][str(i)] = {"origin": origin}
        result = reuse(h, {"test": {A: (NOW + 2 * DAY).isoformat()}})["test"]
        self.assertEqual(result["direct"], 0)
        self.assertEqual(result["ranked"], 1)
