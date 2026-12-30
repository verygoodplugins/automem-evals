"""Reproduce the two blinded inputs and verify that the ablation removes only membership."""

import json
import unittest
from unittest.mock import patch

import path_cases
import writer_probe
import writing_notes


class BlindedWriterTests(unittest.TestCase):
    def setUp(self):
        self.projects = json.loads(
            writer_probe.INPUT.with_name("paths.json").read_text()
        )["dev"]

    def test_exact_input_difference(self):
        before = list(writing_notes.batches(self.projects))
        with patch.object(path_cases, "events", writer_probe.stated):
            after = list(writing_notes.batches(self.projects))
        self.assertEqual(before[1:], after[1:])
        edits = [
            (a, b)
            for a, b in zip(
                before[0]["new"].values(), after[0]["new"].values(), strict=True
            )
            if a != b
        ]
        self.assertEqual(len(edits), 20)
        for a, b in edits:
            self.assertEqual(a.split(), b.split()[:1] + b.split()[2:])

    def test_only_memberships_change(self):
        original = json.loads(
            writer_probe.INPUT.with_name("associations.json").read_text()
        )
        contacts = writer_probe.choices("contacts")
        self.assertEqual(contacts, {d: sorted(rows) for d, rows in original.items()})
        links = writer_probe.expected(self.projects, "membership")
        self.assertEqual([len(rows) for rows in links.values()], [40, 0, 10, 10])
        self.assertEqual(
            {(a, b) for a, b, t in links[1] if t == "PART_OF"},
            {
                (p[0] + "/" + r, p[0] + "/" + r + "_scope")
                for p in self.projects
                for r in ("route", "manual")
            },
        )
