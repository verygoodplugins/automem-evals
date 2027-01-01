"""Offline guards for writer snapshots, isolated graphs and paired scoring."""

import copy
import json
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from score import followups, writer_stages
from worker import CLASSIFIER, WRITERS, replay_classifier
from writers import alternatives


class WriterTest(unittest.TestCase):
    def test_control_and_filtered_graphs(self):
        edges = [
            [0, 1, "LEADS_TO", "strong"],
            [0, 2, "REINFORCES", "strong"],
            [2, 1, "PART_OF", "supported"],
        ]
        graphs = alternatives([1, 1, 2, 2], {"luna": [], "sol": edges})
        self.assertEqual(graphs["luna_cross"], [])
        self.assertEqual(graphs["sol_cross"], [[0, 2, "REINFORCES"]])
        self.assertEqual(
            graphs["control"], [[1, 0, "LEADS_TO"], [1, 3, "REINFORCES"], [3, 0, "PART_OF"]]
        )
        for invalid in [(1, 1), (-1, 0), (0, 3), (1, 0)]:
            with self.assertRaises(AssertionError):
                alternatives(
                    [1, 1, 2], {"luna": [], "sol": edges + [[*invalid, "LEADS_TO", "strong"]]}
                )

    def test_frozen_predictions(self):
        counts = Counter()
        for topic in ("A02", "B01", "C10", "D05"):
            snapshot = json.loads(
                (Path(__file__).parent / "replay" / (topic + ".json")).read_bytes()
            )
            self.assertEqual(snapshot["classifier"], CLASSIFIER)
            self.assertEqual(len(snapshot["histories"]), 5)
            for record in snapshot["histories"]:
                counts.update(source for _, _, source in record["classes"])
                self.assertEqual(set(record), {"classes", "luna", "sol"})
                alternatives(range(len(record["classes"])), record)
        self.assertEqual(counts, {"rules": 1115, "luna": 4312, "reflection": 5})

    def test_classifier_cannot_consume_the_wrong_turn(self):
        classifier = SimpleNamespace(SYSTEM_PROMPT="system")
        groups = [
            {
                "turns": [("", "first"), ("", "second")],
                "classes": [["Pattern", 0.6, "rules"], ["Style", 0.9, "luna"]],
            }
        ]
        queue, size = replay_classifier(classifier, groups)
        self.assertEqual(size, 1)
        create = classifier._get_openai_client().chat.completions.create
        options = {
            "model": CLASSIFIER,
            "max_completion_tokens": 50,
            "extra_body": {"reasoning_effort": "none"},
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "system"},
                {"role": "user", "content": "first"},
            ],
        }
        with self.assertRaises(AssertionError):
            create(**options)
        options["messages"][1]["content"] = "second"
        result = create(**options)
        self.assertEqual(
            json.loads(result.choices[0].message.content), {"type": "Style", "confidence": 0.9}
        )
        self.assertFalse(queue)

    def test_reject_drift_and_missing_repeat(self):
        key = [
            {"group": g, "probe": "OperationTrace" if i == 0 else "other"}
            for g in range(5)
            for i in range(g + 1)
        ]
        self.assertEqual(followups(key), [2, 4, 5, 7, 8, 9, 11, 12, 13, 14])
        groups = [
            {
                "invalid": [1],
                "classes": [["Style", 0.9, "luna"]],
                "writers": {w: [] for w in WRITERS},
            }
            for _ in range(5)
        ]

        def off():
            return {"ranks": [[1]], "scores": [[0.4]], "weight": 0}

        data = {
            "classifier": CLASSIFIER,
            "edges": 0,
            "retired": 5,
            "type_sources": {"luna": 5},
            "stages": [{"age": None, "runs": [off()]}]
            + [
                {
                    "age": a,
                    "writer": w,
                    "mode": "links",
                    "edges": 0,
                    "endpoints": 0,
                    "increased": 0,
                    "repeat_verified": True,
                    "runs": [off(), {"weight": 0.25}],
                }
                for w in WRITERS
                for a in (0, 30)
            ],
        }
        stages, _ = writer_stages(data, groups, key)
        self.assertEqual([len(s["runs"]) for s in stages], [1, 6, 6])
        for bad in (
            {"repeat_verified": False},
            {"writer": "wrong"},
            {"edges": 1},
            {"runs": [dict(off(), scores=[[0.5]]), {"weight": 0.25}]},
        ):
            broken = copy.deepcopy(data)
            broken["stages"][-1].update(bad)
            with self.assertRaises(AssertionError):
                writer_stages(broken, groups, key)
