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
        self.assertEqual(profile.calls, {"vector_write": 1})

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
