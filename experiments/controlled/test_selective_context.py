"""Synthetic source-attribution and token-budget checks."""

import unittest

from context_packing import _chunks, pack_evidence
from selective_context import _metadata, pack_selective


def encode(source):
    return list(source.encode())


class SelectiveContextTests(unittest.TestCase):
    def pack(self, query, docs, budget=512, dates=None):
        out = pack_selective(query, docs, budget, encode, dates=dates)
        self.assertLessEqual(sum(map(len, out)), budget)
        self.assertLessEqual(len(out), 10)
        return [bytes(piece).decode() for piece in out]

    def test_ungated_is_byte_identical(self):
        docs = [
            "assistant: Any news?\nuser: The orchard is open.\nLots of fruit.",
            "Session date: 3 May\nAdele: " + "apple " * 80 + "figs",
        ]
        query = "What fruit grows here?"
        for budget in (0, 1, 29, 100, 512):
            self.assertEqual(
                pack_selective(
                    query, docs, budget, encode, dates=["2022-10-12", "2022-10-13"]
                ),
                pack_evidence(query, docs, budget, encode),
            )

    def test_metadata_indices_match_baseline_chunks(self):
        document = (
            "Session date: Friday\nLeo: One. Two?\n\n" + ("more " * 80) + "!\nAri: é"
        )
        entries = list(_metadata(document, ""))
        self.assertEqual([s for s, *_ in entries], list(_chunks(document)))
        self.assertEqual(entries[2], ("Two?", "Friday", "Leo:"))
        self.assertEqual(entries[-1], ("Ari: é", "Friday", ""))

    def test_role_continuation_across_headings_and_duplicate_text(self):
        docs = [
            "user: garden.\nNotes: Red grape.",
            "assistant: garden.\nuser: garden.\nNotes: Green apple.",
        ]
        # Repeated 'user: garden.' belongs to both documents; selection
        # keeps a single copy. Restore the actual role at each gap.
        rows = self.pack("Who mentioned apple?", docs)
        self.assertTrue(any("user:" in x and "Red grape" in x for x in rows))
        self.assertTrue(any("user:" in x and "Green apple" in x for x in rows))
        self.assertFalse(any("assistant: Notes:" in x for x in rows))

    def test_date_gate_uses_aligned_calendar_days_without_timezone_shifts(self):
        rows = self.pack(
            "When did I buy the boat?",
            ["user: first", "assistant: second", "user: third"],
            dates=["2024-12-31T23:59:00-03:00", "2025-01-03T00:00:00Z", None],
        )
        self.assertEqual(
            rows,
            ["2024-12-31\nuser: first", "2025-01-03\nassistant: second", "user: third"],
        )
        with self.assertRaises(ValueError):
            self.pack("When?", ["user: first"], dates=[])

    def test_header_precedes_external_cutoff_and_does_not_repeat(self):
        docs = [
            "Session date: 8 May 2023\nAna: lake.",
            "Session date: 8 May 2023\nJules: boat.",
        ]
        rows = self.pack("When did Jules buy the boat?", docs, dates=["2024-01-01"] * 2)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(x.count("8 May 2023") == 1 for x in rows))
        self.assertFalse(any("2024" in x for x in rows))

    def test_speaker_query_does_not_add_date(self):
        docs = ["user: Hello.\nRed fruit.", "user: Hello.\nBlue fruit."]
        rows = self.pack("Who mentioned blue fruit?", docs, dates=["2023-01-01"] * 2)
        self.assertTrue(all(x.startswith("user:") for x in rows))
        self.assertTrue(all("2023" not in x for x in rows))

    def test_tight_budget_protects_query_matches_and_source_labels(self):
        query = "When did I buy the cutlery?"
        docs = ["user: bought cutlery."]
        budget = len(encode(docs[0]))
        self.assertEqual(self.pack(query, docs, budget, ["2022-04-04"]), docs)
        # With enough low-priority tail, the day fits without losing
        # the selected source or query terms.
        docs = ["user: cutlery " + "utensils " * 20]
        budget = len(encode(docs[0].strip()))
        rows = self.pack(query, docs, budget, ["2022-04-04"])
        self.assertTrue(rows[0].startswith("2022-04-04\nuser: cutlery"))
        self.assertEqual(len(encode(rows[0])), budget)

    def test_budget_and_passage_cap(self):
        docs = [f"user: note {i}" for i in range(12)]
        dates = [f"2022-02-{i+1:02d}" for i in range(12)]
        for budget in (0, 2, 43, 143, 512):
            rows = self.pack("When did I say note?", docs, budget, dates)
            self.assertEqual(
                len(rows),
                len(pack_evidence("When did I say note?", docs, budget, encode)),
            )
