"""Corpus-only graph construction checks, without a model or network."""

import math
import unittest
from collections import Counter
from unittest.mock import Mock, call

from semantic_graph import semantic_graph


class SemanticGraphTests(unittest.TestCase):
    def test_exact_cosine_inclusive_threshold_and_no_reverse_duplicates(self):
        docs = {"id": "red", 42: "orange", None: "blue"}
        vectors = {"red": [2, 0], "orange": [4, 3], "blue": [0, 7]}
        encode = Mock(side_effect=vectors.__getitem__)
        self.assertEqual(semantic_graph(docs, encode), [("id", 42, "RELATES_TO", 0.8)])
        self.assertEqual(encode.call_args_list, [call(t) for t in docs.values()])
        # Weakest-first write order lets the strongest edges survive recency limits.
        self.assertEqual(
            semantic_graph(docs, encode, min_cosine=0.6),
            [(42, None, "RELATES_TO", 0.6), ("id", 42, "RELATES_TO", 0.8)],
        )

    def test_hub_pruning_keeps_only_reciprocal_nominations(self):
        # All six spokes prefer the center. Only five fit the center's list.
        # Spoke-spoke cosine is 0.81, below their 0.90 cosine with the hub.
        docs = {i: str(i) for i in range(7)}

        def vector(text):
            v = [0.9] + [0.0] * 6
            if int(text):
                v[int(text)] = math.sqrt(1 - 0.9**2)
            return v

        union = semantic_graph(docs, vector)
        mutual = semantic_graph(docs, vector, prune_hubs=True)
        self.assertTrue(set(mutual) < set(union))
        self.assertEqual([b for a, b, *_ in mutual if a == 0], [1, 2, 3, 4, 5])
        self.assertIn((0, 6), [(a, b) for a, b, *_ in union])
        degrees = Counter(k for a, b, *_ in mutual for k in (a, b))
        self.assertLessEqual(max(degrees.values()), 5)
        self.assertEqual(len(union), len({(a, b) for a, b, *_ in union}))
        self.assertTrue(all(a < b for a, b, *_ in union))

    def test_empty_and_malformed_inputs(self):
        self.assertEqual(semantic_graph({}, None), [])
        self.assertEqual(semantic_graph({0: [1]}, list), [])
        for bad in ([0], [], [math.nan], [math.inf], [1, 1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                semantic_graph({0: [1], 1: bad}, list)
        for floor in (math.nan, 0.4, 1.1):
            with self.subTest(floor=floor), self.assertRaises(ValueError):
                semantic_graph({}, None, min_cosine=floor)
