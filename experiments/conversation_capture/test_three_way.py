"""Check the frozen study against independent sources and the original scorer."""

import json
import unittest

from three_way import check as trial
import check as original


class ThreeWayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((trial.HERE / "traces.json").read_text())

    def test_graph_and_calls(self):
        self.assertEqual(set(self.data), set("abcdef"))
        for lane, history in self.data.items():
            with self.subTest(lane=lane):
                counts, _ = trial.audit(lane, history)
                self.assertEqual(counts["verified"], 3)
                self.assertEqual(counts["store_memory"], 3)
                self.assertEqual(counts["associate_memories"], 2)
                self.assertEqual(counts["eligible"], 2 if lane in "cf" else 0)
                self.assertEqual(counts["inline"], 0)
                self.assertEqual(counts["http_writes"], 7)
                self.assertEqual(counts["contacts"], 0)
                for rel in ("PREFERS_OVER", "LEADS_TO", "INVALIDATED_BY"):
                    self.assertEqual(counts[rel], 1)
                # All full project lookups reached the correct contact last.
                self.assertEqual(history["stages"][2]["calls"][1][2].index("m3"), 6)

    def test_fixed_context(self):
        for group in ("abc", "def"):
            expected = [
                "000",
                "000",
                "110" if group == "abc" else "111",
                "111",
                "111",
                "111",
            ]
            for i, flags in enumerate(expected):
                budget = min(trial.pack(self.data[k], i, 100)[1] for k in group)
                for k, flag in zip(group, flags, strict=True):
                    with self.subTest(lane=k, probe=i):
                        row = self.data[k]
                        target = trial.audit(k, row)[1][i]
                        visible, words = trial.pack(row, i, budget)
                        hit, used, _ = original.score.score(
                            row["packets"][i], row["memories"], target, budget
                        )
                        self.assertEqual((hit, used), (int(flag), words))
                        self.assertEqual(hit, int(set(target) <= visible))
                        self.assertLessEqual(used, budget)
