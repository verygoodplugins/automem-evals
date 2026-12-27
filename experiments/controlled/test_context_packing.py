"""Model-free reader packing tests with visible token boundaries."""

import unittest
from unittest.mock import Mock

from context_packing import pack_evidence


class PackerTests(unittest.TestCase):
    def setUp(self):
        self.vocab = {}

    def encode(self, text):
        return [self.vocab.setdefault(word, len(self.vocab)) for word in text.split()]

    def read(self, query, docs, budget):
        ids = pack_evidence(query, docs, budget, self.encode)
        self.assertLessEqual(len(ids), 10)
        self.assertLessEqual(sum(map(len, ids)), budget)
        words = list(self.vocab)
        return [" ".join(words[token] for token in passage) for passage in ids]

    def test_preserves_adjacent_turn_and_source_order(self):
        docs = [
            "The host is Darren.",
            "Extra. On Wednesday. Where is the host staying? At the hostel. Later.",
        ]
        # The second source has a stronger match. The date and answer flank
        # its anchor and the first source stays first in reading order.
        self.assertEqual(
            self.read("Where is the host staying?", docs, 14),
            [
                "The host is Darren.",
                "On Wednesday. Where is the host staying? At the hostel.",
            ],
        )

    def test_same_terms_prefer_a_fresh_source(self):
        docs = ["tram line\nblue\ntram seat", "tram stop"]
        self.assertEqual(self.read("tram", docs, 5), ["tram line blue", "tram stop"])

    def test_rare_query_term_outweighs_frequent_one(self):
        docs = ["box one", "box two", "crane three"]
        self.assertEqual(self.read("box crane", docs, 2), ["crane three"])

    def test_normalized_duplicates_and_gaps_are_not_joined(self):
        docs = ["alpha beta", "first\n Alpha   BETA\nlast", "alpha beta"]
        self.assertEqual(self.read("alpha", docs, 18), ["alpha beta", "first", "last"])

    def test_variable_width_tokens_and_final_partial_passage(self):
        # The repeated prefix requires many tokens despite having few words.
        result = pack_evidence(
            "needle", ["x" * 100 + " needle here"], 12, lambda s: list(map(ord, s))
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]), 12)
        self.assertIn("needle", "".join(map(chr, result[0])))

    def test_limits_and_determinism(self):
        docs = [f"source {i}" for i in range(13)]
        first = self.read("source", docs, 100)
        self.assertEqual(first, docs[:10])
        self.assertEqual(self.read("source", docs, 100), first)
        self.assertEqual(self.read("", [], 12), [])
        self.assertEqual(self.read("source", ["", "  "], 12), [])
        encode = Mock(return_value=[])
        self.assertEqual(pack_evidence("source", docs, 0, encode), [])
        encode.assert_not_called()
        self.assertEqual(pack_evidence("source", docs, 12, encode), [])

    def test_late_match_in_long_unbroken_document(self):
        docs = ["other " * 600 + "tulip orange"]
        self.assertEqual(self.read("tulip", docs, 2), ["tulip orange"])
