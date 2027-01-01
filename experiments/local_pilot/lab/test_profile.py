"""Offline controls. CI uses a shallow checkout without the archived Git objects."""

import ast
import contextlib
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import build_profile
import profile_worker as worker


class ProfileTest(unittest.TestCase):
    def test_graph_write_excludes_sync_and_reads(self):
        profile = worker.Profile()
        graph = Mock()
        proxy = worker.TimedGraph(graph, profile)
        proxy.query("MATCH (m) RETURN m")
        proxy.query("MERGE (m:Memory {id:row.id}) SET m += row")
        statement = "UNWIND $updates AS u MATCH (m:Memory {id:u.id}) SET m.relevance_score = u.score"
        self.assertIs(proxy.query(statement, {"updates": []}), graph.query.return_value)
        self.assertEqual(graph.query.call_count, 3)
        self.assertEqual(profile.calls, {"graph_write": 1})

    def test_vector_write_waits_for_success(self):
        profile = worker.Profile()
        client = Mock()
        proxy = worker.TimedVectors(client, profile)
        proxy.retrieve("collection", ids=[])
        client.batch_update_points.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            proxy.batch_update_points("collection", [], wait=True)
        self.assertFalse(profile.calls)
        client.batch_update_points.side_effect = None
        self.assertIs(proxy.batch_update_points("collection", [], wait=True),
                      client.batch_update_points.return_value)
        client.batch_update_points.assert_called_with("collection", [], wait=True)
        self.assertEqual(profile.calls, {"vector_write": 1, "operations": 0, "points": 0})

    def test_cumulative_checkpoint_boundaries(self):
        profile = worker.Profile()
        profile.start = 0
        profile.seconds.update(cold=2, graph_write=3, vector_write=4, readback=5)
        shadow = SimpleNamespace(timing=dict(sync=6, grouped_decay=15))
        with patch.object(worker, "perf_counter", return_value=33), \
                contextlib.redirect_stdout(io.StringIO()):
            for i in range(1, 365):
                shadow.counts = dict(decay_passes=i, score_pairs=2*i)
                profile.calls["readback"] = i
                profile.checkpoint(shadow, 2)
        self.assertEqual([row["passes"] for row in profile.snapshots],
                         list(range(30, 361, 30)) + [364])
        self.assertEqual(profile.snapshots[-1], dict(
            passes=364, pairs=728, elapsed=33, cold=2, graph_write=3,
            vector_write=4, readback=5, sync=6, scoring=8, other=5,
        ))
        with self.assertRaisesRegex(RuntimeError, "coverage"):
            profile.checkpoint(shadow, 2)

    def test_only_explicit_public_sources(self):
        def fake(pin, name):
            self.assertIn(pin, (build_profile.PILOT, build_profile.LAB))
            if name.endswith("/store_shadow"):
                return 'host="127.0.0.1"'
            if name.endswith("/probe"):
                return 'url=f"http://127.0.0.1:{port}"'
            return "pass"

        with patch.object(build_profile, "source", side_effect=fake):
            script, fixture = build_profile.build()
        call = ast.parse(script).body[-1].value
        files, manifest = map(ast.literal_eval, call.args)
        self.assertEqual(manifest, json.loads(fixture))
        self.assertEqual(len(files), 13)
        self.assertEqual(files["experiments/local_pilot/store_shadow.py"], 'host="graph"')
        self.assertEqual(files["experiments/decay_batching/probe.py"], 'url=f"http://vectors:{port}"')
        for bad in ("", "host host"):
            with self.assertRaises(ValueError):
                build_profile.endpoint(bad, "host", "new")


class EqualScoresTest(unittest.TestCase):
    @staticmethod
    def operation(point, score):
        return SimpleNamespace(
            set_payload=SimpleNamespace(points=[point], payload={"relevance_score": score})
        )

    def setUp(self):
        self.profile = worker.Profile()
        self.vectors = worker.TimedVectors(Mock(), self.profile)

    def test_exact_groups_and_boundaries(self):
        scores = [0.1, 0.10000000000000002, 0.1, 0.0, -0.0, 0.1]
        ops = [self.operation(i, s) for i, s in enumerate(scores)]
        grouped = self.vectors.group_equal_scores(ops)
        self.assertEqual([o.set_payload.points for o in grouped], [[0, 2, 5], [1], [3], [4]])
        self.assertEqual([o.set_payload.points for o in ops], [[i] for i in range(6)])
        self.assertEqual({i: o.set_payload.payload["relevance_score"].hex()
                          for o in grouped for i in o.set_payload.points},
                         {i: s.hex() for i, s in enumerate(scores)})
        self.vectors.batch_update_points("scores", grouped, wait=True)
        self.assertEqual(self.profile.calls, {"operations": 4, "points": 6, "vector_write": 1,
                                              "grouped_batches": 1})
        self.assertEqual(self.vectors.group_equal_scores(ops[:1]), ops[:1])
        self.vectors.client.batch_update_points.assert_called_once_with("scores", grouped, wait=True)

    def test_reject_ambiguous_writes(self):
        for score in [None, True, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                self.vectors.group_equal_scores([self.operation(1, score)])
        with self.assertRaises(ValueError):
            self.vectors.group_equal_scores([self.operation(1, 0.1), self.operation(1, 0.2)])
        for field, value in [("points", [1, 2]), ("filter", {}), ("key", "nested"),
                             ("shard_key", "shard"), ("payload", {"relevance_score": 0.1, "x": 1})]:
            op = self.operation(1, 0.1)
            setattr(op.set_payload, field, value)
            with self.assertRaises(ValueError):
                self.vectors.group_equal_scores([op])

    def test_build_only_changes_batch_input(self):
        call = "replies = vectors.batch_update_points(self.collection_name, ops, wait=True)"

        def fake(pin, name):
            if name.endswith("/store_shadow"):
                return 'host="127.0.0.1"'
            if name.endswith("/probe"):
                return ('url=f"http://127.0.0.1:{port}"\n'
                        'if True:\n            ' + call + '\n            check(len(replies) == len(ops))')
            return "pass"

        with patch.object(build_profile, "source", side_effect=fake):
            built = [build_profile.build(group_equal=g) for g in (False, True)]
        self.assertEqual(built[0][1], built[1][1])
        a, b = [ast.literal_eval(ast.parse(script).body[-1].value.args[0])
                for script, _ in built]
        path = "experiments/decay_batching/probe.py"
        self.assertNotIn("group_equal_scores", a[path])
        self.assertEqual(b[path].count("group_equal_scores"), 1)
        compile(b[path], path, "exec")
        b[path] = b[path].replace("ops = vectors.group_equal_scores(ops)\n            ", "")
        self.assertEqual(a, b)
