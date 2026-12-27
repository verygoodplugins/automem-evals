"""Public checks for the local-only comparison. No access to Docker or corpus files."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.local_pilot.historical.baseline import checksum, product
from experiments.local_pilot.historical.regression import (
    compare,
    normalized,
    requests,
    run,
    slice_events,
)
from experiments.local_pilot.historical.regression_review import evidence, inspect
from experiments.local_pilot.historical.restore import digest
from experiments.local_pilot.historical.sample import save
from experiments.local_pilot.test_events import A, B
from experiments.local_pilot.test_field import DAY, NOW, fixture


def packet(key=A, text="the orchard is open", score=0.5):
    return {
        "content": [{"type": "text", "text": f"[{key}] {text}"}],
        "structuredContent": {
            "query_time_ms": 1,
            "results": [{"memory_id": key, "final_score": score, "created_at": NOW.isoformat()}],
        },
    }


class RegressionTests(unittest.TestCase):
    def test_refuses_ci_and_unpinned_refs(self):
        with patch.dict(os.environ, CI="true"), self.assertRaises(RuntimeError):
            run(None)
        with self.assertRaises(ValueError):
            product(None, None, revision="origin/main")

    def test_induced_subgraph_excludes_missing_target(self):
        h = fixture()
        h["events"].append(
            {
                "kind": "link",
                "sequence": 2,
                "available_at": (NOW + 2 * DAY).isoformat(),
                "payload": {"source": A, "target": B, "relation": "RELATES_TO"},
            }
        )
        self.assertEqual(len(slice_events(h, {A: ""}, 1)), 1)
        self.assertEqual(len(slice_events(h, {A: ""}, None)), 3)
        with self.assertRaises(RuntimeError):
            slice_events(h, {A: "", B: ""}, 1)
        h["events"][0]["kind"] = "delete"
        with self.assertRaises(RuntimeError):
            slice_events(h, {}, None)

    def test_approximate_dates_do_not_supply_target_or_span(self):
        h = fixture()
        h["end"] = (NOW + 14 * DAY).isoformat()
        natural = "What did we decide about the orchard?"
        rows = [
            {
                "clock": NOW.isoformat(),
                "cases": [{"tool_args": {"query": "test"}, "intent_before_call": natural}],
            }
        ]
        cases, labels = requests(rows, h)
        self.assertEqual(cases[1]["args"]["query"], natural)
        self.assertEqual(len(labels), 2)
        for ref in labels:
            index = ref["index"]
            left, right = cases[index]["args"], cases[index + 1]["args"]
            self.assertEqual(left, {k: v for k, v in right.items() if k not in ("start", "end")})
            for token in ("garden path", ref["span"], ref["day"], ref["target"]):
                self.assertNotIn(token, left["query"])
        with self.assertRaises(RuntimeError):
            inspect(cases, {}, [])

    def test_span_must_be_visible_in_correct_source(self):
        ref = {"target": A, "span": "orchard"}
        self.assertTrue(evidence(packet(), ref, "question")["supported"])
        self.assertFalse(evidence(packet(B), ref, "question")["supported"])
        self.assertFalse(evidence(packet(A, "different"), ref, "question")["supported"])

    def test_comparison_ignores_only_volatile_duration(self):
        p = packet()
        p["structuredContent"]["query_time_ms"] = 50
        self.assertEqual(normalized(p), normalized(packet()))
        self.assertNotEqual(normalized(p), normalized(packet(score=0.4)))
        self.assertNotEqual(normalized(p), normalized(packet(B)))

    def test_gate_detects_changes_and_refuses_incomplete_or_drifted_inputs(self):
        for changed, expected in [
            (packet(), "matched"),
            (packet(B), "review"),
            (packet(text="closed"), "review"),
            (packet(score=0.4), "review"),
        ]:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                save(root / "requests.json", [{}])
                save(root / "extra.json", {})
                for arm, body in [("base", packet()), ("candidate", changed)]:
                    d = root / arm
                    d.mkdir()
                    save(d / "packets.json", {"0": body})
                    save(
                        d / "receipt.json",
                        {
                            "revision": arm,
                            "requests": 1,
                            "sources": 1,
                            "cases": digest([{}]),
                            "queries": digest({}),
                            "packets": checksum(d / "packets.json"),
                        },
                    )
                revisions = ["base", "candidate"]
                self.assertEqual(compare(root, revisions)["status"], expected)
                with self.assertRaises(RuntimeError):
                    compare(root, revisions[::-1])
                (root / "candidate/packets.json").write_text("{}")
                with self.assertRaises(RuntimeError):
                    compare(root, revisions)
