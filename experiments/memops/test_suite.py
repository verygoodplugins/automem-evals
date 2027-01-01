"""Offline checks for the VPS adapter. They never start the benchmark client."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import report
import suite
from score import compare, key_for, signal_stages
from worker import REV, isolate, prior_reads


class SignalsTest(unittest.TestCase):
    def test_only_first_question_selects_prior_reads(self):
        groups = [
            {
                "turns": [[f"2026-01-{i + 1:02d}T00:00:00Z", ""] for i in range(20)],
                "queries": [{}, {}],
            }
            for _ in range(5)
        ]
        ranks = [list(range(10)), list(range(10, 20))] * 5
        prior, placebo = prior_reads(groups, ranks)
        self.assertEqual(prior, {(g, i) for g in range(5) for i in range(5)})
        self.assertEqual(placebo, {(g, i) for g in range(5) for i in range(10, 15)})

    def test_replacement_uses_bounds_only_for_the_specified_target(self):
        before = {"scores": [[0.5]], "ranks": [[2]]}
        after = {"scores": [[0.6]], "ranks": [[2]], "rel": [[0.6]], "weight": 0.25}
        self.assertEqual(compare(before, after, [{2}], [{2}])["replacement_bounds"], 1)
        self.assertEqual(compare(before, after, [{2}], [set()])["max_error"], 0.05)
        for out_of_bounds in [0.4, 0.7]:
            after["scores"][0][0] = out_of_bounds
            with self.assertRaises(AssertionError):
                compare(before, after, [{2}], [{2}])

    def test_trace_queries_never_count_towards_the_score(self):
        groups = [
            {
                "turns": [[f"2026-01-{i + 1:02d}T00:00:00Z", ""] for i in range(20)],
                "queries": [{}] * size,
                "edges": [[0, 1, "INVALIDATED_BY"]],
                "invalid": [[0, "old"]],
            }
            for size in (5, 5, 6, 5, 4)
        ]
        key = [
            {"group": g, "probe": "OperationTrace" if i == 0 else "TargetBinding"}
            for g, group in enumerate(groups)
            for i in range(len(group["queries"]))
        ]
        ranks = [list(range(10)) for _ in key]
        prior, placebo = prior_reads(groups, ranks)
        stages = [{"age": None, "runs": [{"ranks": ranks}]}]
        for age in (0, 30):
            for mode in ("age", "stock", "links", "access", "placebo", "both", "full"):
                stages.append({"age": age, "mode": mode, "runs": [{"ranks": ranks, "weight": 0.0}]})
        data = {
            "stages": stages,
            "edges": 5,
            "retired": 5,
            "prior": list(prior),
            "placebo": list(placebo),
        }
        _, keep = signal_stages(data, groups, key)
        self.assertEqual(len(keep), 20)
        self.assertEqual({key[i]["probe"] for i in keep}, {"TargetBinding"})
        data["prior"].pop()
        with self.assertRaises(AssertionError):
            signal_stages(data, groups, key)

    def test_isolation_subtracts_the_same_age_baseline(self):
        memory = {"id": "a", "last_accessed": "old"}
        for mode, expected in {
            "age": 0.4,
            "stock": 0.5,
            "links": 0.1,
            "access": 0.2,
            "both": 0.3,
            "full": 0.7,
            "placebo": 0,
        }.items():
            with self.subTest(mode=mode):
                engine = SimpleNamespace(relationship_preservation=0.1)

                def original(m, engine=engine):
                    return (
                        0.4 + engine.relationship_preservation + 0.2 * (m["last_accessed"] == "now")
                    )

                engine.calculate_relevance_score = original
                isolate(engine, mode, {"a": (0, 0)}, {"a"}, {(0, 0)}, set(), "now")
                self.assertAlmostEqual(engine.calculate_relevance_score(memory), expected)
                self.assertEqual(engine.relationship_preservation, 0.1)
                self.assertEqual(memory["last_accessed"], "old")


class ReplayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stem = Path(tmp.name) / "A02"
        self.job = {
            "id": "a" * 16,
            "sha": REV,
            "state": "passed",
            "cleaned": True,
            "fixture_sha256": hashlib.sha256(b"{}").hexdigest(),
            "script_sha256": hashlib.sha256(suite.WORKER.read_bytes()).hexdigest(),
        }

    @patch("suite.subprocess.check_output")
    @patch("suite.subprocess.run")
    def test_restart_watches_existing_id_then_uses_completed_result(self, submit, watch):
        self.stem.with_suffix(".submit").write_text(json.dumps(self.job))
        watch.return_value = json.dumps({"receipt": self.job}).encode()
        suite.run_job(self.stem, b"{}")
        suite.run_job(self.stem, b"{}")
        submit.assert_not_called()
        watch.assert_called_once_with([suite.BENCH, "watch", self.job["id"]])

    @patch("suite.subprocess.run")
    @patch("suite.subprocess.check_output")
    def test_submit_only_public_fixture(self, watch, submit):
        def fake(command, stdout, check):
            path = command[command.index("--fixture") + 1]
            self.assertEqual(path.read_bytes(), b"{}")
            self.assertIn("--reviewed-public", command)
            self.assertIn("--notify", command)
            stdout.write(json.dumps(self.job).encode())

        submit.side_effect = fake
        watch.return_value = json.dumps({"receipt": self.job}).encode()
        self.stem.with_suffix(".key.json").write_bytes(b"LOCAL KEY")
        suite.run_job(self.stem, b"{}")
        submit.assert_called_once()

    @patch("suite.subprocess.run")
    def test_mismatched_receipt_is_rejected(self, submit):
        self.stem.with_suffix(".submit").write_text(json.dumps(self.job))
        self.stem.with_suffix(".result").write_text(
            json.dumps({"receipt": dict(self.job, id="wrong")})
        )
        with self.assertRaises(ValueError):
            suite.run_job(self.stem, b"{}")
        submit.assert_not_called()

    def test_report_rejects_mixed_core_revisions(self):
        for name, revision in (("long", "a"), ("long25", "b")):
            (self.stem.parent / (name + ".result")).write_text(
                json.dumps({"receipt": {"sha": revision}})
            )
        with self.assertRaisesRegex(ValueError, "Mixed"):
            report.check_revisions(self.stem.parent, ["long", "long25"])

    def test_key_from_another_fixture_fails(self):
        self.stem.with_suffix(".json").write_bytes(b"{}")
        self.stem.with_suffix(".key.json").write_text(
            json.dumps({"fixture_sha256": self.job["fixture_sha256"], "questions": [1, 2]})
        )
        self.assertEqual(key_for(self.stem), [1, 2])
        self.stem.with_suffix(".json").write_bytes(b'{"other":true}')
        with self.assertRaises(ValueError):
            key_for(self.stem)

    @patch("suite.subprocess.check_output")
    def test_reject_bad_download_before_caching(self, watch):
        self.stem.with_suffix(".submit").write_text(json.dumps(self.job))
        watch.return_value = json.dumps({"receipt": dict(self.job, id="wrong")}).encode()
        with self.assertRaises(ValueError):
            suite.run_job(self.stem, b"{}")
        self.assertFalse(self.stem.with_suffix(".result").exists())

    @patch("suite.subprocess.check_output")
    @patch("suite.subprocess.run")
    def test_offline_needs_the_original_job_and_worker(self, submit, watch):
        with self.assertRaises(ValueError):
            suite.run_job(self.stem, b"{}", offline=True)
        other = dict(self.job, script_sha256="wrong")
        self.stem.with_suffix(".submit").write_text(json.dumps(other))
        self.stem.with_suffix(".result").write_text(json.dumps({"receipt": other}))
        with self.assertRaisesRegex(ValueError, "Worker changed"):
            suite.run_job(self.stem, b"{}", offline=True)
        submit.assert_not_called()
        watch.assert_not_called()

    @patch("builtins.print")
    def test_no_swaps_is_a_valid_result(self, output):
        run = {"weight": 0.25, "ranks": [[1, 2]]}
        with (
            patch("report.key_for", return_value=[{"group": 0}]),
            patch(
                "report.read",
                side_effect=[
                    {"days": 50, "groups": [{"turns": []}]},
                    {"metrics": {"stages": [{}, {"runs": [run, run]}]}},
                ],
            ),
        ):
            report.displacement(self.stem.parent, ["A02"], 1)
        output.assert_called_once_with("0 swaps at weight 0.25.")
