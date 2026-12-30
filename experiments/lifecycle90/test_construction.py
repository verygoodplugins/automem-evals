"""Offline writer, bundle and matched context guards."""

import json
import unittest

import construction
import construction_report as report
import writing_notes


class ConstructionTests(unittest.TestCase):
    def setUp(self):
        self.projects = json.loads((construction.HERE / "paths.json").read_text())[
            "dev"
        ]

    def test_writer_input(self):
        batches = list(writing_notes.batches(self.projects))
        self.assertEqual([len(b["new"]) for b in batches], [110, 60, 20, 10])
        self.assertEqual([len(b["retired"]) for b in batches], [0, 0, 20, 10])
        for batch in batches:
            self.assertEqual(set(batch), {"day", "new", "retired"})
            for key, text in batch["new"].items():
                self.assertRegex(key, "^[0-9a-f]{6}$")
                self.assertIsInstance(text, str)

    def test_associations(self):
        links = report.proposals(self.projects)
        self.assertEqual([len(day) for day in links.values()], [20, 0, 10, 10])
        for day in links.values():
            for a, b, t in day:
                self.assertEqual(t, "RELATES_TO")
                self.assertEqual(a.partition("/")[0], b.partition("/")[0])

    def test_budget_and_shortened_text(self):
        # First segment is 4 words, inline summary consumes 2 more.
        packet = [[0, [-2, "S"]], [1]]
        self.assertEqual(report.facts(packet, [4, 3], 8, [0, 1]), (0, 6))
        self.assertEqual(report.facts(packet, [4, 3], 9, [0, 1]), (1, 9))
        self.assertEqual(report.facts([[0, [-2, "S"]]], [4, 2], 6, [0, 1]), (0, 6))
        with self.assertRaises(AssertionError):
            report.pack([[0]] * 6, [1], 100)

    def test_parallel_edges_require_retained_type(self):
        # The similarity edge to the same target fits before PART_OF.
        row = [0, [1, "R"], [2, "S"], [2, "P"]]
        self.assertFalse(report.has_path([row], [4, 2, 2], 8, [0, 1, 2]))
        self.assertTrue(report.has_path([row], [4, 2, 2], 10, [0, 1, 2]))
        self.assertFalse(report.has_path([row], [4, 2, 2], 6, [0, 1, 2]))

    def test_writer_assembly(self):
        for writer in construction.WRITERS:
            code = construction.build(writer)
            self.assertIn(f"WRITER = {writer!r}", code)
            self.assertEqual(code.count("class Study:"), 1)
            self.assertIn("assert app.enrich_memory", code)
            self.assertIn("assert written == explicit", code)
            self.assertEqual("PROPOSALS = {}" in code, writer != "agent")
