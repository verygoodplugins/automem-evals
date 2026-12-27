"""Offline regression checks for the semantic and confidence comparisons."""

import unittest
from unittest.mock import Mock

import tracks


class TrackTests(unittest.TestCase):
    def test_native_linker_sees_only_corpus_ids(self):
        call = Mock(return_value=dict(edges=1, incident=2))
        info = tracks.link_corpus(call, {1: "one", 2: "two"}, {}, None, "native")
        call.assert_called_once_with("/lab/semantic", {"ids": ["one", "two"]})
        self.assertEqual(info["edges"], 1)

    def test_projection_writes_semantic_strength(self):
        call = Mock()
        docs = {"a": [1, 0], "b": [0.8, 0.6]}
        info = tracks.link_corpus(call, {"a": "one", "b": "two"}, docs, list, "mutual")
        call.assert_called_once_with(
            "/associate",
            dict(memory1_id="one", memory2_id="two", type="RELATES_TO", strength=0.8),
        )
        self.assertEqual(info, dict(edges=1, incident=2))

    def test_baseline_and_negative_scoring(self):
        call = Mock(return_value={"results": [], "count": 0})
        r = tracks.measure(
            call,
            {"limit": 2},
            {},
            "default",
            tracks.ARMS["default"],
            "longmemeval_abs",
            [],
        )
        call.assert_called_once_with("/recall", limit=2)
        self.assertTrue(r["hit"])
        self.assertFalse(
            tracks.measure(call, {"limit": 2}, {}, "default", {}, "locomo", ["a"])[
                "hit"
            ]
        )

    def test_rejects_silent_failure_and_graph_fanout(self):
        for arm, fields in [
            ("advisory", {"evidence_check": {"mode": "advisory", "unavailable": True}}),
            ("adaptive", {}),
            ("selective", {}),
            (
                "selective",
                {
                    "expansion": {
                        "mode": "selective",
                        "similarity": True,
                        "expanded_count": 2,
                    }
                },
            ),
            ("default", {"expansion": {"enabled": True}}),
        ]:
            with self.subTest(arm=arm), self.assertRaises(RuntimeError):
                tracks.measure(
                    Mock(return_value=dict(count=0, results=[], **fields)),
                    {"limit": 2},
                    {},
                    arm,
                    tracks.ARMS[arm],
                    "holdout",
                    [],
                )

    def test_rejects_unexpected_order_changes(self):
        base = {"keys": ["a", "b"]}
        for arm in ["advisory", "adaptive", "combined"]:
            with self.subTest(arm=arm), self.assertRaises(RuntimeError):
                tracks.validate(
                    {
                        "default": base,
                        "selective": base,
                        arm: dict(keys=["b", "a"], adopted=False),
                    }
                )

    def test_confidence_coverage_excludes_skipped_and_negative_empty_lists(self):
        rows = [
            {"positive": pos, "advisory": {"hit": hit, "confidence": score}}
            for pos, hit, score in [
                (True, True, 0.75),
                (False, True, 1.0),
                (True, False, None),
            ]
        ]
        self.assertEqual(
            tracks.confidence_audit(rows),
            {"0.75-1.00": dict(n=2, covered=1, mean=0.875)},
        )
