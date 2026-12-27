"""Model-free dialogue packing tests with synthetic turn and time controls."""

import unittest
from unittest.mock import Mock

from aware_packing import pack_aware


class AwarePackingTests(unittest.TestCase):
    def read(self, query, docs, budget):
        ids = pack_aware(query, docs, budget, lambda s: list(s.encode()))
        self.assertLessEqual(len(ids), 10)
        self.assertLessEqual(sum(map(len, ids)), budget)
        return [bytes(part).decode() for part in ids]

    def test_selects_speaker_and_keeps_source_timestamp(self):
        date = "Session date: 3:10 pm on May 1, 2024"
        text = date + "\nFran: lake swim.\nLúcia: pool swim."
        expected = date + "\nLúcia: pool swim."
        self.assertEqual(
            self.read("Where did Lúcia swim?", [text], len(expected.encode())),
            [expected],
        )
        self.assertEqual(self.read("swim", [text], len(date)), [])

    def test_temporal_match_does_not_invent_absolute_date(self):
        docs = ["John: lake swim.", "John: swim yesterday."]
        self.assertEqual(
            self.read("When did John swim?", docs, len(docs[1])), [docs[1]]
        )
        self.assertEqual(self.read("swim", docs, 100), docs)

    def test_matching_session_date_beats_document_order(self):
        docs = [f"Session date: {day} May 2023\nAna: built kite." for day in (8, 9)]
        self.assertEqual(
            self.read("What did Ana build on 9 May 2023?", docs, len(docs[1])),
            [docs[1]],
        )
        self.assertEqual(self.read("Who built the kite?", ["\n".join(docs)], 120), docs)

    def test_neighboring_turns_preserve_reply_in_reading_order(self):
        text = (
            "Session date: March 20\nLou: Hello!\nJay: Which train?\nLou: The express."
        )
        self.assertEqual(
            self.read("Which train did Jay ask about?", [text], len(text)), [text]
        )

    def test_first_person_user_and_multiline_role_content(self):
        text = "assistant: proposed kite.\nuser: kite colors:\nBlue: wings\nGreen: tail"
        expected = "user: kite colors: Blue: wings Green: tail"
        self.assertEqual(
            self.read("What is my kite?", [text], len(expected)), [expected]
        )

    def test_late_answer_has_mandatory_label_and_header(self):
        date = "Session date: 17 June"
        text = date + "\nAna: " + "other " * 120 + "orange tulip"
        result = self.read("What color is Ana's tulip?", [text], 60)
        self.assertTrue(result[0].startswith(date + "\nAna: "))
        self.assertTrue(result[0].endswith("orange tulip"))

    def test_topic_coverage_and_normalized_dedup(self):
        docs = ["user: tram east", "user: tram west", "user: shop cafe"]
        self.assertEqual(self.read("tram shop", docs, 30), [docs[0], docs[2]])
        self.assertEqual(self.read("tram", docs + [docs[0].upper()], 200), docs)

    def test_ten_passage_cap_and_empty_cases(self):
        docs = [f"user: note {i}" for i in range(20)]
        self.assertEqual(self.read("note", docs, 999), docs[:10])
        self.assertEqual(self.read("?", ["", " \n ", "Session date: test"], 10), [])
        encode = Mock()
        self.assertEqual(pack_aware("note", docs, 0, encode), [])
        encode.assert_not_called()
