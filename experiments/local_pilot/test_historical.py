"""Standard library tests. No private records, model, database service or network required."""

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from experiments.local_pilot.historical import baseline, evaluate, restore, sample


def example():
    return json.loads(Path(__file__).with_name("case.example.json").read_text())


class TestPrivateSample(unittest.TestCase):
    def test_grouping_transitive(self):
        queries = [
            ("s1", "permit number today is 2025"),
            ("s2", "permit number today is 2026"),
            ("s2", "how should I set up new builds"),
            ("s3", "how should I set up fresh builds"),
            ("s4", "totally unrelated topic"),
        ]
        rows = [(s, sample.signature({"query": q}), None, {}) for s, q in queries]
        ids = sample.groups(rows)
        self.assertEqual(len(set(ids[:4])), 1)
        self.assertNotEqual(ids[0], ids[4])

    def test_sampler_keeps_zeros_skips_nonranked_and_no_later_turn(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
          CREATE TABLE tool_calls(id INTEGER PRIMARY KEY, session_id, tool_name, server_name,
                                  input, output, status, started_at);
          CREATE TABLE interactions(session_id, role, content, created_at);
          CREATE TABLE sessions(id, parent_id);
        """)
        db.executemany(
            "INSERT INTO sessions VALUES (?,?)", [("child", "a"), ("a", None)]
        )
        for i, session in enumerate(("a", "child", "c", "d", "e")):
            db.execute(
                "INSERT INTO tool_calls VALUES (?,?, 'recall_memory','memory', ?, ?, 'success', ?)",
                (
                    i,
                    session,
                    json.dumps({"query": session}),
                    '{"results":[]}',
                    1741222222000,
                ),
            )
            db.executemany(
                "INSERT INTO interactions VALUES (?, ?, ?, ?)",
                [
                    (session, "user", "intent", 1741222221000),
                    (session, "assistant", "hidden", 1741222221500),
                    (session, "user", "future", 1741222223000),
                ],
            )
        for args in (
            {"memory_id": "x"},
            {"tags": ["foo"], "exhaustive": True},
            {"query": "[redacted]"},
        ):
            db.execute(
                "INSERT INTO tool_calls VALUES (NULL,'s','recall_memory','memory',?,NULL,'success',?)",
                (json.dumps(args), 1741222222000),
            )
        data, info = sample.sample(db, 3, {"development": 2, "sealed": 2})
        self.assertEqual((info["eligible"], info["groups"]), (5, 4))
        self.assertEqual(sample.sample(db, 3, {"development": 2, "sealed": 2})[0], data)
        cases = data["development"] + data["sealed"]
        self.assertEqual(len({c["group"] for c in cases}), 4)
        self.assertTrue(
            all(c["cases"][0]["intent_before_call"] == "intent" for c in cases)
        )
        self.assertNotIn("results", json.dumps(data))

    def test_reject_git(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".git").touch()
            with self.assertRaises(ValueError):
                sample.new_private_dir(Path(d) / "secret")


class TestRestore(unittest.TestCase):
    @unittest.skipUnless(
        os.getenv("PILOT_MCP_ROOT"), "requires pinned MCP sources and tsx"
    )
    def test_actual_mcp_serializer(self):
        requests = []

        def callback(path):
            requests.append(parse_qs(urlsplit(path).query))
            return {"results": []}

        with baseline.bridge(Path(os.environ["PILOT_MCP_ROOT"])) as replay:
            replay(
                {
                    "queries": ["apple pie", "orange + ice"],
                    "tags": ["fruit", "cake"],
                    "current_only": False,
                    "expand_relations": False,
                    "sort": "updated_asc",
                },
                callback,
            )
            replay({"tags": ["fruit"]}, callback)
        self.assertEqual(
            requests,
            [
                {
                    "queries": ["apple pie", "orange + ice"],
                    "tags": ["fruit", "cake"],
                    "current_only": ["false"],
                    "expand_relations": ["false"],
                    "sort": ["updated_asc"],
                },
                {"tags": ["fruit"]},
            ],
        )

    def test_preserve_source_drift(self):
        g = {
            "nodes": [
                {
                    "labels": ["Memory"],
                    "id": n,
                    "properties": {"id": str(n), "tags": ["a"]},
                }
                for n in (1, 2)
            ],
            "relationships": [{"source_id": 1, "target_id": 3}],
        }
        v = {
            "points": [{"id": n, "payload": {"tags": ["b"]}} for n in ("1", "3")],
            "stats": {"vector_size": 3},
        }
        stats = restore.inspect(g, v)
        self.assertEqual(
            (stats["graph_only"], stats["vector_only"], stats["dangling"]), (1, 1, 1)
        )
        self.assertEqual(stats["unequal"]["tags"], 1)
        with self.assertRaises(ValueError):
            restore.identifier("Bad) MATCH (x")

    def test_aa_order_and_zero(self):
        seen = []
        calls = [lambda a: a, lambda a: a]

        def replay(args, call):
            seen.append((calls.index(call), args["limit"]))
            return {
                "content": [{"text": "empty"}],
                "structuredContent": {"results": []},
            }

        class Tokenizer:
            def encode(self, text, **kwargs):
                self.ids = [1]
                return self

        result = baseline.compare(
            replay, calls, [{"limit": 1}, {"limit": 2}], Tokenizer(), 2
        )
        self.assertEqual(
            seen[:8], [(0, 1), (0, 2), (1, 2), (1, 1), (1, 1), (1, 2), (0, 2), (0, 1)]
        )
        self.assertEqual((result["zero_hits"], result["invocations"]), (2, 12))
        self.assertFalse(any(result["differences"].values()))

    def test_reject_empty_and_semantic_controls(self):
        for args in (
            {},
            {"time_query": "  "},
            {"tags": [""]},
            {"tags": ["ok"], "query": "secret"},
            {"tags": ["ok"], "embedding": []},
            {"tags": ["ok"], "queries": ["q"]},
            {"tags": ["ok"], "memory_id": "id"},
            {"tags": ["ok"], "scope": "unknown"},
        ):
            self.assertFalse(baseline.filter_only(args))
        self.assertTrue(baseline.filter_only({"time_query": "last week"}))

    def test_no_sealed_or_unmatched_encoder(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "controls.json"
            row = example()
            row["cases"] = row["cases"][:1]
            path.write_text(json.dumps([row] * 10))
            with self.assertRaises(ValueError):
                baseline.requests(path)
            row["cases"][0]["tool_args"] = {"tags": ["fictional"]}
            path.write_text(json.dumps([row] * 10))
            self.assertEqual(baseline.requests(path), [{"tags": ["fictional"]}] * 10)
            row["split"] = "sealed"
            path.write_text(json.dumps([row] * 10))
            with self.assertRaises(ValueError):
                baseline.requests(path)


class TestReaderAndJudge(unittest.TestCase):
    def test_reader_only_gets_visible_evidence(self):
        scenario = example()
        case = scenario["cases"][1]
        span = case["review_only"]["required_facts"][0]["span"]
        packet = {"content": [{"text": span}], "structuredContent": {"results": []}}

        def read(payload):
            self.assertEqual(set(payload), {"clock", "intent", "quoted_packet"})
            return {"answer": span, "quotes": [span], "abstain": False}

        answer = evaluate.reader(case, packet, scenario["clock"], read)
        self.assertEqual(answer["answer"], span)
        self.assertEqual(
            evaluate.evidence(
                case, packet, scenario["clock"], scenario["source_versions"]
            )["history_supported"],
            1,
        )
        with self.assertRaises(KeyError):
            evaluate.evidence(
                case, packet, "2025-01-01T00:00:00Z", scenario["source_versions"]
            )
        with self.assertRaises(ValueError):
            evaluate.reader(
                case,
                packet,
                scenario["clock"],
                lambda _: {
                    "answer": "fiction",
                    "quotes": ["invented"],
                    "abstain": False,
                },
            )

    def test_judge_receives_no_labels_or_metadata(self):
        pair = next(evaluate.fixture())
        pair["review_only"]["required_facts"][0]["gold"] = "LEAK"
        pair["review_only"]["notes"] = pair["group"] = "LEAK"
        self.assertNotIn("LEAK", json.dumps(evaluate.blinded(pair, True)))
        pair["split"] = "sealed"
        with self.assertRaises(ValueError):
            evaluate.blinded(pair, False)

    def test_swaps_and_quotes(self):
        pairs = list(evaluate.fixture())

        def judge(payload):
            self.assertNotIn("gold", payload)
            self.assertNotIn("group", payload)
            return evaluate.literal(payload)

        self.assertEqual(evaluate.calibrate(pairs, judge)["stable_matches"], 20)

        def biased(payload):
            return {
                "verdict": "A",
                "quotes": [{"side": "A", "span": payload["A"]}],
                "missing": [],
                "stale": [],
            }

        self.assertEqual(evaluate.calibrate(pairs, biased)["order_sensitive"], 20)

        def bad(payload):
            return {
                "verdict": "A",
                "quotes": [{"side": "B", "span": "invented"}],
                "missing": [],
                "stale": [],
            }

        self.assertEqual(evaluate.calibrate(pairs, bad)["invalid_decisions"], 40)

    def test_human_packet_and_reconciliation(self):
        pairs = list(evaluate.fixture())
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "human"
            evaluate.human_forms(pairs, root)
            form = root / "review.json"
            rows = json.loads(form.read_text())
            self.assertNotIn("gold", rows[0])
            self.assertEqual(len(rows), 40)
            for row in rows:
                row.update(evaluate.literal(row))
            form.write_text(json.dumps(rows))
            self.assertEqual(evaluate.load_gold(pairs, root), pairs)
            rows[0]["A"] = "tampered"
            form.write_text(json.dumps(rows))
            with self.assertRaises(ValueError):
                evaluate.load_gold(pairs, root)


if __name__ == "__main__":
    unittest.main()
