"""Check the real ruleset/scorer against synthetic responses without a server."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_rulesets as runner


class SyntheticSession(unittest.TestCase):
    def test_request_and_score_across_all_three_phases(self):
        rules = runner.load_ruleset("bare_tag_1m_v2")
        manifest = runner.load_manifest("corpus_v1.manifest.json")
        scenarios = runner.load_scenarios("session_start_v1")["scenarios"]
        self.assertEqual({row["phase"] for row in scenarios}, {1, 2, 3})
        self.assertEqual(len({row["id"] for row in scenarios}), len(scenarios))

        for case in scenarios:
            with self.subTest(scenario=case["id"]):
                labels = set(case["expected_hit_tags"])
                expected = {
                    mid for mid, hits in manifest["memory_to_scenarios"].items()
                    if labels.intersection(hits)
                }
                reverse = set()
                for label in labels:
                    matches = manifest["scenario_to_memories"][label]
                    self.assertTrue(matches)
                    reverse.update(matches)
                self.assertEqual(expected, reverse)
                self.assertTrue(expected)
                # First a decoy, then one nested hit. Test both rank and denominator.
                reply = {"results": [{"id": "decoy"}, {"memory": {"id": min(expected)}}]}
                phase = case["phase"]
                with patch.object(runner, "get_recall", return_value=reply) as recall:
                    result = runner.run_phase("http://unused.invalid", "", rules, phase, case)
                params = recall.call_args.args[2]
                if phase == 1:
                    self.assertEqual(params["tags"], ["preference"])
                    self.assertFalse({"query", "queries"}.intersection(params))
                elif phase == 2:
                    self.assertEqual(params["queries"][0], case["query"])
                    self.assertEqual(params["tags"], [case["project_slug"]])
                    self.assertEqual(params["tag_match"], "exact")
                    self.assertEqual(params["time_query"], "last 90 days")
                else:
                    self.assertEqual(params["query"], case["query"])
                    self.assertEqual(params["tags"], ["bugfix", "solution"])
                scores = runner.score_scenario(result, case, manifest, at_k=1)
                self.assertEqual(scores["expected_in_corpus"], len(expected))
                self.assertEqual(scores["rank_of_first_hit"], 2)
                self.assertEqual(scores["hits_in_top_k"], 0)
                self.assertAlmostEqual(scores["recall"], 1 / len(expected))
                empty = runner.score_scenario({"response": {"results": []}}, case, manifest)
                self.assertEqual(empty["recall"], 0)
                self.assertIsNone(empty["rank_of_first_hit"])
