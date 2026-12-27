import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from trace_inventory import inspect_backup, month, shape


class InventoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "copy with ? in name.db"
        con = sqlite3.connect(self.path)
        con.execute("""CREATE TABLE tool_calls(
            id INTEGER PRIMARY KEY, session_id TEXT, interaction_id TEXT, tool_name TEXT,
            server_name TEXT, input TEXT, output TEXT, status TEXT, started_at)""")
        q = '{"query":"PRIVATE", "tags":["secret-project"], "expand_relations":true}'
        swapped = json.dumps(dict(reversed(list(json.loads(q).items()))))
        for tool, args, status, server, session in [
            ("memory.recall_memory", q, "success", "memory", "A"),
            ("mcp__memory__recall_memory", swapped, "success", "memory", "A"),
            ("recall_memory", q, "success", None, "B"),
            ("recall", '{"time_query":"today"}', "success", "memory", "C"),
            ("automem_recall_memory", '{"memory_id":"PRIVATE"}', "success", None, "B"),
            ("memory.recall", '{"exhaustive":true,"tags":["x"]}', "success", None, "X"),
            ("memory.recall_memory", "broken", "success", None, "X"),
            ("memory.recall_memory", None, "success", None, "X"),
            ("memory.recall_memory", q, "skipped", "memory", "Y"),
            ("recall_memory", q, "error", "memory", "Y"),
            ("recall_memory", q, "success", "unrelated", "Y"),
            ("recall-other", q, "success", "unrelated", "Y"),
            ("store_memory", q, "success", "memory", "Z"),
        ]:
            con.execute(
                "INSERT INTO tool_calls VALUES(NULL,?,?,?,?,?,?,?,?)",
                (
                    session,
                    "PRIVATE-ID",
                    tool,
                    server,
                    args,
                    "PRIVATE-OUTPUT" if session != "C" else None,
                    status,
                    "2026-03-01T00:01:00+05:00",
                ),
            )
        con.commit()
        con.close()

    def test_inventory(self):
        original = self.path.read_bytes()
        record = inspect_backup(self.path)
        self.assertEqual(self.path.read_bytes(), original)
        c = record["counts"]
        self.assertEqual(c["ranked_candidates"], 4)
        self.assertEqual(c["distinct_ranked_inputs"], 2)
        self.assertEqual(c["ranked_sessions"], 3)
        self.assertEqual(c["distinct_session_input_pairs"], 3)
        self.assertEqual(c["with_nonempty_output"], 3)
        self.assertEqual(c["invalid_json"], 1)
        self.assertEqual(c["missing_input"], 1)
        self.assertEqual(c["ambiguous_server"], 1)
        self.assertEqual(c["unrecognized_name"], 1)
        self.assertEqual(record["ranked_features"]["expand_relations"], 3)
        self.assertEqual(record["ranked_months"], {"2026-02": 4})
        self.assertEqual(record["success_shapes"]["direct_id"], 1)
        self.assertEqual(record["success_shapes"]["enumeration"], 1)
        self.assertNotIn("PRIVATE", json.dumps(record))
        self.assertNotIn("secret-project", json.dumps(record))

    def test_empty_and_wal(self):
        missing = self.path.parent / "missing.db"
        with self.assertRaises(FileNotFoundError):
            inspect_backup(missing)
        self.assertFalse(missing.exists())
        Path(str(self.path) + "-wal").write_bytes(b"fixture")
        with self.assertRaises(ValueError):
            inspect_backup(self.path)

    def test_schema(self):
        empty = self.path.parent / "empty.db"
        sqlite3.connect(empty).close()
        with self.assertRaises(ValueError):
            inspect_backup(empty)

    def test_shapes(self):
        self.assertEqual(shape({"queries": ["1", "2"], "tags": ["tag"]}), "multi_query")
        self.assertEqual(
            shape({"query": "abc", "embedding": [1, 2]}), "provided_vector"
        )
        self.assertEqual(shape({"tags": ["tag"]}), "tags_only")
        self.assertEqual(shape({"priority_ids": ["id"]}), "priority_only")
        self.assertEqual(shape({"query": ""}), "other_or_empty")

    def test_dates(self):
        self.assertEqual(month(1697212800), month(1697212800000))
        self.assertEqual(month(1697212800), "2023-10")
        self.assertEqual(month("invalid"), "unparsed")


if __name__ == "__main__":
    unittest.main()
