"""Audit captured tool use and score both frozen VPS receipts without network access."""

import json
import unittest
import tempfile
import sys
import subprocess
from collections import Counter

from revised import trial


class RevisedTest(unittest.TestCase):
    def test_writes(self):
        histories = json.loads((trial.HERE / "traces.json").read_text())
        seeds = json.loads((trial.HERE.parent / "traces.json").read_text())
        self.assertEqual(set(histories), set("abcdefgh"))
        for arm, lanes in trial.GROUPS.items():
            revised = arm.startswith("revised")
            for lane, project in zip(lanes, ("Marlin", "Kestrel"), strict=True):
                with self.subTest(lane=lane):
                    h = histories[lane]
                    self.assertEqual(h["project"], project)
                    memories = h["memories"]
                    seed = seeds["a" if project == "Marlin" else "b"]["db"]["memories"]
                    for key in ("m1", "m2", "m3", "m4", "m5"):
                        for field in ("content", "tags", "type"):
                            self.assertEqual(memories[key][field], seed[key][field])
                    self.assertEqual(
                        [k for k, m in memories.items() if m["retired"]], ["m1"]
                    )
                    stored, edges = {}, set()
                    counts = Counter()
                    for stage in h["stages"][:2]:
                        for i, (name, args, result) in enumerate(stage["calls"]):
                            counts[name] += 1
                            if name == "associate_memories":
                                self.assertTrue(result["success"])
                                edges.add(
                                    (
                                        args["memory1_id"],
                                        args["memory2_id"],
                                        args["type"],
                                        args["strength"],
                                    )
                                )
                            elif name == "store_memory":
                                key = result["memory_id"]
                                stored[args["type"]] = key
                                self.assertEqual(
                                    memories[key]["content"], args["content"]
                                )
                                self.assertTrue(
                                    any(
                                        n == "recall_memory" and key in r
                                        for n, _, r in stage["calls"][i + 1 :]
                                    )
                                )
                                if args["type"] == "Preference":
                                    self.assertEqual(
                                        result["superseded_memory_id"], "m1"
                                    )
                                    self.assertTrue(result["association_created"])
                                    edges.add(("m1", key, "INVALIDATED_BY", 0.9))
                                else:
                                    self.assertEqual(
                                        bool(args.get("associations")), revised
                                    )
                                    requested = args.get("associations", [])
                                    actual = result.get("associations", [])
                                    self.assertEqual(len(actual), len(requested))
                                    for index, link in enumerate(requested):
                                        a, b = key, link["target_id"]
                                        if link.get("direction") == "in":
                                            a, b = b, a
                                        returned = actual[index]
                                        self.assertEqual(returned["index"], index)
                                        edge = (a, b, link["type"], link["strength"])
                                        self.assertEqual(edge, (
                                            returned["memory1_id"], returned["memory2_id"],
                                            returned["relation_type"], returned["strength"],
                                        ))
                                        edges.add(edge)
                            else:
                                self.assertEqual(name, "recall_memory")
                    self.assertEqual(counts["store_memory"], 3)
                    self.assertEqual(counts["associate_memories"], 0 if revised else 2)
                    self.assertEqual(sum(h["requests"].values()), 5 if revised else 7)
                    self.assertCountEqual(edges, map(tuple, h["edges"]))
                    types = {(a, b, t) for a, b, t, _ in edges}
                    self.assertIn((stored["Decision"], "m2", "PREFERS_OVER"), types)
                    self.assertIn(("m5", stored["Insight"], "LEADS_TO"), types)
                    for key in ("m3", "m4"):
                        self.assertEqual(
                            (stored["Decision"], key, "RELATES_TO") in types, revised
                        )
                    for name, args, ids in h["stages"][2]["calls"]:
                        self.assertEqual(name, "recall_memory")
                        if args.get("state_mode") != "history":
                            self.assertNotIn("m1", ids)

    def test_cli_fails_closed(self):
        cmd = [sys.executable, "-B", str(trial.HERE / "trial.py")]
        receipt = trial.HERE / "vps1.json"
        with tempfile.TemporaryDirectory() as tmp:
            directory = trial.Path(tmp)
            missing = directory / "missing.json"
            existing = directory / "trial.py"
            existing.write_text("keep")
            for args in [
                ["--verify", missing, receipt],
                ["--verify", receipt, receipt],
                ["--generate", directory],
            ]:
                with self.subTest(args=args):
                    result = subprocess.run(cmd + args, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(existing.read_text(), "keep")
                    self.assertEqual(list(directory.iterdir()), [existing])

    def test_replays(self):
        first, second = [trial.verify(trial.HERE / f"vps{i}.json") for i in (1, 2)]
        self.assertEqual(first, second)
        f, _ = trial.fixture()
        for pair in "12":
            base, copy = "revised" + pair, "minus" + pair
            self.assertEqual(f["stores"][base], f["stores"][copy])
            expected = {
                (p + "Decision", p + c, "RELATES_TO")
                for p in ("Marlin", "Kestrel")
                for c in ("m3", "m4")
            }

            def links(arm):
                return {tuple(e) for e in f["links"][arm]}

            self.assertLess(links(copy), links(base))
            self.assertEqual({e[:3] for e in links(base) - links(copy)}, expected)
        scores = list(trial.compare(first))
        self.assertEqual(len(scores), 24)
        for row in scores:
            control, revised, removed = row[-2]
            self.assertLessEqual(max(revised, removed), control)
            self.assertEqual(row[4], row[-1])
        self.assertEqual(
            tuple(map(sum, zip(*(r[-2] for r in scores)))), (2092, 2030, 1968)
        )
        for column, page, fix in [(4, (0, 3, 1), (2, 3, 3)), (5, (0, 4, 1), (3, 3, 3))]:
            for kind, expected in [
                ("page", page),
                ("fix", fix),
                ("handoff", (0, 0, 0)),
                ("preference", (4, 4, 4)),
                ("primary", (4, 4, 4)),
                ("secondary", (4, 4, 4)),
            ]:
                rows = [r[column] for r in scores if r[2] == kind]
                self.assertEqual(tuple(map(sum, zip(*rows, strict=True))), expected)
