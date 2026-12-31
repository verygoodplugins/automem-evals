"""Reissue logged actions against a clean simulator in an isolated directory."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check


class CaptureTests(unittest.TestCase):
    def test_histories(self):
        for lane, trace in check.TRACES.items():
            with self.subTest(lane=lane), tempfile.TemporaryDirectory() as tmp:
                db = trace["db"]
                records = {
                    k: dict(db["memories"][k]) for k in ("m1", "m2", "m3", "m4", "m5")
                }
                records["m1"].pop("retired")
                file = Path(tmp) / "db.json"
                file.write_text(
                    json.dumps(
                        {"memories": records, "edges": [], "inline": db["inline"]}
                    )
                )
                tool = shutil.copy(check.HERE / "memory.py", tmp)
                self.assertEqual(len(trace["calls"]), 3)
                for session in trace["calls"]:
                    self.assertTrue(session)
                    for args, expected in session:
                        result = json.loads(
                            subprocess.check_output(
                                [sys.executable, "-B", tool, json.dumps(args)]
                            )
                        )
                        if args["action"] == "recall":
                            result = [r["id"] for r in result]
                        self.assertEqual(result, expected)
                self.assertEqual(json.loads(file.read_text()), db)

    def test_control_stores(self):
        f, g = check.fixture()
        for arm in ("current", "combined"):
            self.assertEqual(f["stores"][arm], f["stores"][arm + "_plain"])
            self.assertEqual(g[arm], g[arm + "_plain"])
            self.assertTrue(f["links"][arm])
            self.assertFalse(f["links"][arm + "_plain"])

    def test_published_scores(self):
        check.audit()
        hits = check.check(check.HERE / "vps.json")
        for arm, expected in {
            "current": "00110111",
            "combined": "00010111",
            "current_plain": "00110011",
            "combined_plain": "00110011",
        }.items():
            self.assertEqual(hits[arm], [(int(x), int(x)) for x in expected])

    def test_worker_builds(self):
        compile(check.worker(), "trial.py", "exec")

    def test_bad_direction_rejects_entire_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool = shutil.copy(check.HERE / "memory.py", tmp)
            db = {"memories": {"m1": {}}, "edges": [], "inline": True}
            file = Path(tmp) / "db.json"
            file.write_text(json.dumps(db))
            args = dict(action="store", content="fix", tags=[], type="Insight",
                        importance=0.8, confidence=0.9, associations=[
                            dict(target_id="m1", direction="incoming", type="LEADS_TO")])
            result = subprocess.check_output([sys.executable, "-B", tool, json.dumps(args)])
            self.assertIn("direction", json.loads(result)["error"])
            self.assertEqual(json.loads(file.read_text()), db)
