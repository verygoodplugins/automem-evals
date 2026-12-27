"""Private replay guardrails on fictional inputs only."""

import json
import sqlite3
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from experiments.local_pilot.historical import coverage, semantic
from experiments.local_pilot.historical import semantic_vectors as vectors


class TestArchive(unittest.TestCase):
    def test_strict_development(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / "development.json"
            rows = [
                {
                    "split": "development",
                    "surface": "explicit_mcp",
                    "group": str(i),
                    "cases": [{}],
                }
                for i in range(50)
            ]
            f.write_text(json.dumps(rows))
            self.assertEqual(len(coverage.development(root)), 50)
            rows[-1]["split"] = "sealed"
            f.write_text(json.dumps(rows))
            with self.assertRaises(ValueError):
                coverage.development(root)

    def test_archive_ambiguity_and_empty(self):
        with sqlite3.connect(":memory:") as db:
            db.execute(
                "create table tool_calls(tool_name, server_name, input, output, started_at, status)"
            )
            cases = []
            for idx in range(3):
                args = {"query": str(idx)}
                clock = "2026-03-01T10:00:00Z"
                cases.append({"clock": clock, "cases": [{"tool_args": args}]})
                content = [] if idx == 0 else [{"memory_id": "orchard"}]
                response = json.dumps(
                    {"structuredContent": {"results": content, "count": len(content)}}
                )
                for _ in range(2 if idx == 2 else 1):
                    db.execute(
                        "insert into tool_calls values('recall_memory','memory',?,?,?,'success')",
                        (json.dumps(args), response, clock),
                    )
            stats, labels = coverage.archive_index(db, cases)
            self.assertEqual(labels, {0: [], 1: ["orchard"]})
            self.assertEqual(stats["development_outputs"]["ambiguous_or_missing"], 1)
            self.assertIsNone(
                coverage.archived_response(
                    '{"structuredContent":{"results":[],"count":2}}'
                )[1]
            )

    def test_private_locator(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "refs"
            p.write_text("{}")
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                vectors.locator(p)
            p.chmod(0o600)
            self.assertEqual(vectors.locator(p), {})


class TestProxy(unittest.TestCase):
    def test_disallow_semantic_override(self):
        for args in [
            {},
            {"query": " "},
            {"queries": ["ok", ""]},
            {"query": "apple", "embedding": [1]},
            {"query": "apple", "memory_id": "a"},
            {"query": "apple", "expand_entities": 1},
            {"tags": ["fruit"], "exhaustive": True},
            {"query": "apple", "review_only": {}},
            {"query": "apple", "limit": True},
            {"query": "apple", "min_score": float("nan")},
        ]:
            self.assertFalse(semantic.valid_args(args))
        self.assertTrue(
            semantic.valid_args({"query": "apple", "expand_entities": True})
        )
        self.assertTrue(semantic.valid_args({"time_query": "today"}))

    def test_mcp_wire_equivalence(self):
        args = {
            "queries": ["apple juice", "lime"],
            "tags": ["fruit"],
            "scope_fallback": False,
        }
        path = (
            "/recall?queries=apple+juice&queries=lime&tags=fruit&scope_fallback=false"
        )
        semantic.validate_request(path, args)
        for bad in [
            path + "&limit=5",
            path.replace("lime", "lemon"),
            path.replace("false", "true"),
            path.replace("recall", "memory"),
            "https://invalid.example" + path,
        ]:
            with self.assertRaises(ValueError):
                semantic.validate_request(bad, args)

    def test_cached_documents_only(self):
        unit = [1.0] + [0.0] * (vectors.DIM - 1)
        encoder = vectors.Encoder.__new__(vectors.Encoder)
        encoder.db = sqlite3.connect(":memory:")
        self.addCleanup(encoder.db.close)
        encoder.stats = Counter()
        encoder.db.execute("create table documents(key,vector)")
        encoder.db.execute(
            "insert into documents values(?,?)",
            (vectors.source_text("apple"), vectors.BIN.pack(*unit)),
        )
        g = {
            "nodes": [
                {
                    "id": 1,
                    "labels": ["Memory"],
                    "properties": {"id": "a", "content": "apple"},
                }
            ],
            "relationships": [],
        }
        v = {
            "points": [{"id": "a", "payload": {"content": "apple"}, "vector": [2]}],
            "stats": {"vector_size": 1},
        }
        proxy = semantic.reembed(g, v, encoder)
        self.assertEqual(proxy["points"][0]["vector"], unit)
        self.assertEqual(proxy["points"][0]["payload"], v["points"][0]["payload"])
        self.assertEqual(v["points"][0]["vector"], [2])
        with self.assertRaises(ValueError):
            encoder.document("edited", require_hit=True)
        for values in ([1], [0.0] * vectors.DIM, [float("nan")] * vectors.DIM):
            with self.assertRaises(ValueError):
                vectors.verified(values)

    def test_swallowed_vector_error(self):
        client = Mock()
        client.search.side_effect = ValueError("test")
        counter = semantic.SearchCounter(client)
        encoder = SimpleNamespace(stats=Counter())

        def server(path):
            encoder.stats["query_calls"] += 1
            try:
                counter.search()
            except ValueError:
                return {
                    "status": "success",
                    "vector_search": {"enabled": True, "matched": False},
                }

        with self.assertRaises(RuntimeError):
            semantic.invoke(
                lambda args, call: call("/recall?query=apple"),
                {"query": "apple"},
                server,
                counter,
                encoder,
                None,
            )

    def test_logged_overlap(self):
        rows = {0: {"ids": ["a", "b"]}, 1: {"ids": []}, 2: {"ids": ["b"]}}
        stats = semantic.archival(rows, {0: ["b", "old"], 1: []}, {"a", "b"})
        self.assertEqual(stats["any_overlap"], 1)
        self.assertEqual(stats["absent_from_snapshot"], 1)
        self.assertEqual(stats["both_empty"], 1)
        self.assertEqual(stats["comparable"], 2)


if __name__ == "__main__":
    unittest.main()
