"""Synthetic-only tests for development history linkage and blind extraction."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import UUID

from experiments.local_pilot.historical.observed import (
    compare,
    extract,
    linked,
    measure,
    parse_visible,
    read,
    score,
)
from experiments.local_pilot.historical.sample import save

FIRST = str(UUID(int=1))
SECOND = str(UUID(int=2))
WHEN = "2026-01-02T03:04:05+00:00"
FACT = "The apricot harvest starts on Friday."
OTHER = "Harvest festival closes at sunset."


def packet():
    return {
        "content": [
            {
                "type": "text",
                "text": f"Found 2 memories:\n\n1. {FACT} [tag] (importance: 0.6) score=0.712 [vector]\n   ID: {FIRST}\n   Created: 2026-01-01\n\n2. {OTHER} [tag] score=0.6 [vector]\n   ID: {SECOND}\n   Created: 2026-01-01",
            }
        ],
        "structuredContent": {"count": 2, "results": [{"memory_id": FIRST}, {"memory_id": SECOND}]},
    }


def clipped():
    p = packet()
    p["content"][0]["text"] = (
        f"Found 3 memories (showing 2) (notes):\n\n{FACT}\n  ID: {FIRST}\n  Created: now\n\n"
        f"{OTHER}\n  ID: {SECOND}\n  Created: now\n\n"
        "[Response budget: showing 2 of 3 results; 1 omitted. Content shown as previews.]"
    )
    info = p["structuredContent"]
    info["count"] = 3
    info["truncation"] = {"applied": True, "omitted_results": 1, "reason": "response_token_budget"}
    info["results"][0]["content"] = "Invisible mango"
    return p


def case(n):
    return {
        "surface": "explicit_mcp",
        "split": "development",
        "group": hashlib.sha256(str(n).encode()).hexdigest(),
        "clock": WHEN,
        "cases": [
            {
                "tool_args": {"query": "apricot harvest", "limit": 2},
                "intent_before_call": "unrelated question",
                "review_only": {"fact": "hidden answer"},
            }
        ],
    }


def seed(db):
    db.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, parent_id TEXT)")
    db.execute("INSERT INTO sessions VALUES ('child','0')")
    db.execute(
        "CREATE TABLE tool_calls (id INTEGER PRIMARY KEY, session_id, tool_name, server_name, started_at, input, status, output)"
    )
    db.execute(
        "INSERT INTO tool_calls VALUES (1,'child','recall_memory','memory',?,?,'success',?)",
        (WHEN, json.dumps({"limit": 2, "query": "apricot harvest"}), json.dumps(packet())),
    )


class ObservedTests(unittest.TestCase):
    def test_exact_link_only_and_duplicates(self):
        with closing(sqlite3.connect(":memory:")) as db:
            seed(db)
            for column, value in [
                ("started_at", "2026-01-02T03:04:06Z"),
                ("session_id", "other"),
                ("input", json.dumps({"query": "apricot harvest"})),
                ("server_name", "wrong"),
                ("status", "failed"),
            ]:
                db.execute(
                    "INSERT INTO tool_calls SELECT NULL,session_id,tool_name,server_name,started_at,input,status,output FROM tool_calls WHERE id=1"
                )
                db.execute(
                    f"UPDATE tool_calls SET {column}=? WHERE id=last_insert_rowid()", (value,)
                )
            result, stats = linked(db, [case(0)])
            self.assertEqual(stats, {"unique": 1})
            self.assertEqual(result[0], packet())
            db.execute("PRAGMA query_only=OFF")
            db.execute(
                "INSERT INTO tool_calls SELECT NULL,session_id,tool_name,server_name,started_at,input,status,output FROM tool_calls WHERE id=1"
            )
            self.assertEqual(linked(db, [case(0)]), ({}, {"ambiguous": 1}))

    def test_layouts(self):
        expected = [(FIRST, FACT), (SECOND, OTHER)]
        for layout in [
            packet()["content"][0]["text"],
            f"Found 2 memories:\n\n{FACT}\n  ID: {FIRST}\n  Created: now\n  Score: 0.8\n\n{OTHER}\n  ID: {SECOND}\n  Created: now",
            f"Found 2 memories:\n1. {FACT}\nID: {FIRST}\nScore: 0.7\n2. {OTHER}\nID: {SECOND}\nScore: 0.6",
            f"[{FIRST}] {FACT}\n[{SECOND}] {OTHER}\n[Notes: sample.]",
        ]:
            self.assertEqual(parse_visible(layout), expected)
            self.assertEqual(read("apricot harvest", layout)["quote"], FACT)
        self.assertEqual(parse_visible("No memories found."), [])
        self.assertTrue(read("harvest", "No memories found matching your query.")["abstain"])

    def test_reject_ambiguous_evidence(self):
        text = packet()["content"][0]["text"]
        for malformed in (text.replace("Found 2", "Found 3"), text.replace("2. ", "1. "), ""):
            with self.assertRaises(ValueError):
                parse_visible(malformed)
        p = packet()
        p["structuredContent"]["results"].reverse()
        with self.assertRaises(ValueError):
            extract(p, "apricot")

    def test_hidden_content_and_metadata_do_not_reach_reader(self):
        p = packet()
        p["structuredContent"]["results"][0]["content"] = "private mango"
        self.assertTrue(extract(p, "private mango")["reader"]["abstain"])
        self.assertTrue(extract(p, "importance vector")["reader"]["abstain"])
        self.assertTrue(extract(p, "apricot kiwi")["reader"]["abstain"])
        self.assertEqual(extract(p, "harvest")["reader"]["rank"], 1)

    def test_truncation_counts_only_visible_rows(self):
        p = clipped()
        observed = extract(p, "invisible mango")
        self.assertTrue(observed["reader"]["abstain"])
        self.assertEqual(observed["ids"], [FIRST, SECOND])
        self.assertEqual(observed["spans"], [FACT, OTHER])
        self.assertEqual(extract(p, "apricot harvest")["reader"]["quote"], FACT)
        p["structuredContent"]["count"] = 2  # A client can also count the visible subset.
        _, stats = measure([case(0)], {0: p})
        self.assertEqual(stats["ranked_rows"], 2)
        self.assertEqual(stats["omitted_rows"], 1)
        self.assertEqual(stats["clipped_packets"], 1)

    def test_disagreeing_truncation_signals_excluded(self):
        for field in ("count", "header", "trailer", "omitted", "applied", "reason", "extra_row"):
            p = clipped()
            info = p["structuredContent"]
            info["count"] = 2
            if field == "count":
                info["count"] = 4
            elif field == "header":
                p["content"][0]["text"] = p["content"][0]["text"].replace(
                    "3 memories (showing 2)", "2 memories"
                )
            elif field == "trailer":
                p["content"][0]["text"] = p["content"][0]["text"].replace("1 omitted", "2 omitted")
            elif field == "omitted":
                info["truncation"]["omitted_results"] = 2
            elif field == "applied":
                info["truncation"]["applied"] = False
            elif field == "reason":
                del info["truncation"]["reason"]
            else:
                info["results"].append({"memory_id": str(UUID(int=3))})
            records, stats = measure([case(0)], {0: p})
            self.assertEqual(records, {}, field)
            self.assertEqual(stats["unparsed"], 1, field)
            self.assertEqual(stats["abstained"], 0, field)

    def test_budgeted_item_blocks_leave_trailer_out_of_evidence(self):
        p = clipped()
        p["content"] = [
            {"type": "text", "text": f"[{FIRST}] {FACT}"},
            {"type": "text", "text": f"[{SECOND}] {OTHER}"},
            {
                "type": "text",
                "text": "[Notes: control. Response budget: showing 2 of 3 results; 1 omitted.]",
            },
        ]
        result = extract(p, "response budget")
        self.assertEqual(result["spans"], [FACT, OTHER])
        self.assertTrue(result["reader"]["abstain"])
        self.assertEqual(result["omitted_rows"], 1)

    def test_directional_agreement(self):
        a = extract(packet(), "apricot harvest")
        b = extract({"content": [{"type": "text", "text": "No memories found."}]}, "harvest")
        counts = compare({0: a, 1: b, 2: a, 3: b, 4: a}, {0: a, 1: a, 2: b, 3: b})
        self.assertEqual(counts["paired"], 4)
        self.assertEqual(counts["common_top5"], 2)
        for k in (
            "both_empty",
            "both_answered",
            "both_abstained",
            "same_answer",
            "lost_answer",
            "gained_answer",
            "left_quote_in_right_evidence",
        ):
            self.assertEqual(counts[k], 1)

    def test_end_to_end_and_private_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            locator = root / "inputs.json"
            sample = root / "development.json"
            packets = root / "packets.json"
            database = root / "backup.db"
            save(locator, {"db": str(database), "sample": str(root)})
            save(sample, [case(n) for n in range(50)])
            save(packets, [{"index": 0, "packet": packet()}])
            with closing(sqlite3.connect(database)) as db:
                seed(db)
                db.commit()
            database.chmod(0o600)
            out = root / "report"
            summary = score(locator, {"stock": packets}, out)
            self.assertEqual(summary["pairs"]["observed_to_stock"]["same_answer"], 1)
            for value in (FIRST, FACT, "apricot", str(root)):
                self.assertNotIn(value, json.dumps(summary))
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            for f in out.iterdir():
                self.assertEqual(f.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                score(locator, {}, out)
            locator.chmod(0o644)
            with self.assertRaises(ValueError):
                score(locator, {}, root / "forbidden")
            locator.chmod(0o600)
            (root / "backup.db-wal").write_bytes(b"unfinished")
            with self.assertRaises(ValueError):
                score(locator, {}, root / "forbidden")


if __name__ == "__main__":
    unittest.main()
