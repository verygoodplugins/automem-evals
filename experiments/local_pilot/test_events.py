"""Reconstruct fictional events without any access to a user's tool logs."""

import hashlib
import json
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

from experiments.local_pilot.clock import Clock, Event
from experiments.local_pilot.historical.events import (
    archive_coverage,
    build,
    held_out,
    probe_key,
    reconstruct,
)
from experiments.local_pilot.historical.sample import sample

A, B, C = (str(UUID(int=n)) for n in (1, 2, 3))
START = 1_800_000_000


def database(path=":memory:"):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE tool_calls (
          id INTEGER PRIMARY KEY, server_name, tool_name, status, input, output,
          session_id, interaction_id, started_at, completed_at);
        CREATE TABLE sessions (id, parent_id);
    """)
    return db


def put(db, name, args, response, end, *, start=None, session="test", status="success"):
    db.execute(
        "INSERT INTO tool_calls VALUES (NULL,?,?,?,?,?,?,NULL,?,?)",
        (
            "memory",
            name,
            status,
            json.dumps(args),
            json.dumps(response),
            session,
            START + (end - 1 if start is None else start),
            START + end,
        ),
    )


def ok(**body):
    return {"structuredContent": body}


def store(db, mid=A, end=3, **kwargs):
    put(
        db, "memory.store_memory", {"content": "Orchard original", **kwargs}, ok(memory_id=mid), end
    )


class TestEvents(unittest.TestCase):
    def setUp(self):
        self.db = database()
        self.addCleanup(self.db.close)

    def test_completion_order_and_no_future_revision(self):
        source_time = "2026-01-02T03:04:05-08:00"
        store(self.db, timestamp=source_time, tags=["orchard"], metadata={"source": "fixture"})
        put(
            self.db,
            "update_memory",
            {"memory_id": A, "content": "Orchard last"},
            ok(memory_id=A),
            11,
            start=4,
        )
        put(
            self.db,
            "memory.update_memory",
            {"memory_id": A, "content": "Orchard first"},
            ok(memory_id=A),
            6,
            start=5,
        )
        result = reconstruct(self.db, set(), set())
        self.assertEqual(result["counts"], {"create": 1, "edit": 2})
        self.assertEqual(result["event_metadata"]["0"]["tags"], ["orchard"])
        events = [Event(**row) for row in result["events"]]
        self.assertEqual(events[0].timestamp, source_time)
        clock = Clock(result["start"], events)
        clock.advance(events[1].available_at)
        self.assertEqual(clock.graph[A].content, "Orchard first")
        clock.advance(result["end"])
        self.assertEqual(clock.graph[A].content, "Orchard last")

    def test_orphans_errors_and_partial_batches_are_excluded(self):
        store(self.db)
        store(self.db, B, content="[redacted]")
        store(self.db, C, timestamp="2050-04-04T00:00:00Z")
        put(self.db, "store_memory", {"content": "skip"}, ok(memory_id=B), 4, status="failed")
        put(self.db, "store_memory", {"content": "skip"}, ok(memory_id=B, success=False), 5)
        put(self.db, "store_memory", {"content": "skip"}, {"isError": True, **ok(memory_id=B)}, 6)
        put(
            self.db,
            "store_memory",
            {"memories": [{"content": "skip"}, {"content": "skip"}]},
            ok(memory_ids=[B], stored=1),
            7,
        )
        put(
            self.db,
            "memory.update_memory",
            {"memory_id": B, "content": "future"},
            ok(memory_id=B),
            8,
        )
        put(
            self.db,
            "associate_memories",
            {"memory1_id": A, "memory2_id": B, "type": "TEST"},
            ok(success=True),
            9,
        )
        put(
            self.db,
            "memory.update_memory",
            {"memory_id": A, "content": "wrong"},
            ok(memory_id=B),
            10,
        )
        result = reconstruct(self.db, set(), set())
        self.assertEqual(result["counts"], {"create": 1})

    def test_batch_alignment_directed_links_and_text_ack(self):
        put(
            self.db,
            "store_memory",
            {"memories": [{"content": "A"}, {"content": "B"}]},
            ok(memory_ids=[A, B], stored=2),
            3,
        )
        put(
            self.db,
            "store_memory",
            {"content": "C"},
            {"content": [{"text": f"Memory stored successfully!\nMemory ID: {C}"}]},
            3,
        )
        put(
            self.db,
            "memory.associate_memories",
            {"memory1_id": B, "memory2_id": A, "type": "RELATES_TO", "strength": 0.8},
            ok(success=True),
            5,
        )
        put(self.db, "memory.delete_memory", {"memory_id": A}, ok(success=True, memory_id=A), 6)
        result = reconstruct(self.db, set(), set())
        self.assertEqual([e["payload"]["id"] for e in result["events"][:3]], [A, B, C])
        self.assertEqual(result["event_metadata"]["3"]["strength"], 0.8)
        self.assertEqual(result["events"][3]["payload"]["source"], B)
        self.assertEqual(result["counts"], {"create": 3, "delete": 1, "link": 1})

    def test_probe_access_suppression_and_no_retrieved_text(self):
        store(self.db)
        query = {"query": "withheld question"}
        response = ok(mode="ranked", results=[{"memory_id": A, "content": "do not ingest"}] * 2)
        put(self.db, "recall_memory", query, response, 5)
        put(self.db, "recall_memory", query, response, 6, session="excluded")
        put(self.db, "recall_memory", query, response, 7)
        put(self.db, "recall_memory", {**query, "expand_relations": True}, response, 8)
        put(
            self.db,
            "recall_memory",
            {"memory_id": A},
            ok(mode="id_fetch", results=[{"memory_id": A}]),
            9,
        )
        result = reconstruct(self.db, {"excluded"}, {probe_key(START + 4, query)})
        self.assertEqual(result["counts"], {"create": 1, "access": 2})
        self.assertEqual(result["event_metadata"]["1"]["origin"], "ranked_return")
        self.assertEqual(result["event_metadata"]["2"]["origin"], "direct_id")
        self.assertNotIn("do not ingest", json.dumps(result))
        self.assertNotIn("withheld question", json.dumps(result))
        with self.assertRaises(ValueError):
            reconstruct(self.db, {"excluded"}, {probe_key(START + 900, query)})

    def test_archive_coverage_does_not_import_a_later_revision(self):
        store(self.db)
        put(
            self.db,
            "update_memory",
            {"memory_id": A, "content": "Newer"},
            ok(memory_id=A),
            2 * 86400,
        )
        result = reconstruct(self.db, set(), set())
        before = json.dumps(result)
        graph = {
            "timestamp": "20270116_123456",
            "nodes": [
                {"labels": ["Memory"], "properties": {"id": A, "content": "Orchard original"}},
                {"labels": ["Memory"], "properties": {"id": B, "content": "Unobserved"}},
            ],
        }
        self.assertEqual(
            archive_coverage(result["events"], graph),
            {
                "observed_before_archive_day": 1,
                "archived": 2,
                "shared": 1,
                "same_content": 1,
            },
        )
        self.assertEqual(json.dumps(result), before)

    def test_exact_split_reproduction_and_exclusive_private_file(self):
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent)
            db = database(root / "closed.db")
            store(db)
            sessions = []
            for i in range(110):
                word = chr(97 + i // 26) + chr(97 + i % 26)
                session = "s" + word
                sessions.append(session)
                db.execute("INSERT INTO sessions VALUES (?, ?)", (session + "-child", session))
                put(
                    db,
                    "recall_memory",
                    {"query": word},
                    ok(results=[{"memory_id": A}]),
                    10 + i,
                    session=session,
                )
            db.commit()
            sampled, stats = sample(db, seed=5)
            manifest = {"seed": 5, "sample": stats}
            locked = {group["group"] for k in ("calibration", "sealed") for group in sampled[k]}
            withheld = held_out(db, manifest)
            for s in sessions:
                excluded = hashlib.sha256(s.encode()).hexdigest() in locked
                self.assertEqual(s in withheld, excluded)
                self.assertEqual(s + "-child" in withheld, excluded)
            db.close()
            spec = {"db": str(root / "closed.db"), "sample": str(root)}
            for name, value in (
                ("inputs", spec),
                ("manifest", manifest),
                ("development", sampled["development"]),
                ("filter_controls", []),
            ):
                (root / f"{name}.json").write_text(json.dumps(value))
            target = root / "timeline.json"
            info = build(root / "inputs.json", target)
            self.assertEqual(info["counts"], {"create": 1, "access": 10})
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                build(root / "inputs.json", target)
