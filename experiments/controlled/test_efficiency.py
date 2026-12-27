"""Contract checks for the matched recall replay, without models or stores."""

import unittest

from efficiency import (
    ARMS,
    assess,
    audit_report,
    compare,
    report,
    spaced_sample,
    validate_fast,
    validate_reuse,
)


def sample():
    return {
        "positive": True,
        "category": "fact",
        **{
            arm: dict(
                keys=["lead", "other"],
                hit=False,
                status="weak" if "evidence_check" in flags else "unchecked",
                ms=10,
                attempted=False,
                adopted=False,
                candidates=0,
                expanded=0,
                chars=8,
                enabled=0,
                telemetry=dict(
                    retrieval_count=1,
                    inference_count=0,
                    verification_count=int(arm == "independent"),
                    verified=False,
                ),
            )
            for arm, flags in ARMS.items()
        },
    }


class EfficiencyTests(unittest.TestCase):
    def test_check_only_an_accepted_proposal(self):
        row = sample()
        row["fast"].update(
            keys=["lead", "gold"],
            hit=True,
            attempted=True,
            adopted=True,
            status="supported",
        )
        proposal = row["verified"]
        proposal["attempted"] = True
        with self.assertRaisesRegex(RuntimeError, "exactly"):
            validate_fast(row)
        proposal["telemetry"]["verification_count"] = 1
        validate_fast(row)  # Independent check rejected the proposal.
        proposal.update(
            keys=["lead", "gold"], hit=True, adopted=True, status="supported"
        )
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            validate_fast(row)
        proposal["telemetry"]["verified"] = True
        validate_fast(row)

    def test_block_extra_calls_and_unapproved_changes(self):
        row = sample()
        row["graph_fast"]["telemetry"]["retrieval_count"] = 2
        with self.assertRaisesRegex(RuntimeError, "extra search"):
            validate_fast(row)
        for arm in ("fast", "graph_fast", "verified", "graph_verified", "independent"):
            row = sample()
            row[arm]["keys"].reverse()
            with self.assertRaises(RuntimeError):
                validate_fast(row)

    def test_coverage_is_distinct_from_correctly_returning_no_results(self):
        positive, negative, skipped = sample(), sample(), sample()
        positive["advisory"].update(hit=True)
        negative.update(positive=False)
        negative["advisory"].update(hit=True, status="supported")
        skipped["advisory"].update(status="skipped")
        self.assertEqual(
            assess([positive, negative, skipped], "advisory"),
            {"covered_weak": 1, "uncovered_supported": 1, "unscored": 1},
        )

    def test_audit_separates_rejected_gains_from_negative_promotions(self):
        positive, negative = sample(), sample()
        negative["positive"] = False
        positive["adaptive"].update(adopted=True, hit=True, verification_score=0.5)
        negative["combined"].update(adopted=True, verification_score=0.99)
        audit = audit_report([positive, negative], {})["policies"]
        self.assertEqual(audit["adaptive"]["rejected_gain"], 1)
        self.assertEqual(audit["adaptive"]["after_verification"], 0)
        self.assertEqual(audit["combined"]["accepted_negative_promotion"], 1)
        negative["combined"]["verification_score"] = None
        with self.assertRaises(RuntimeError):
            audit_report([negative], {})

    def test_reuse_requires_the_same_first_assessment(self):
        row = sample()
        row["reuse"] = row.pop("fast")
        row["adaptive"]["telemetry"]["initial_status"] = "weak"
        row["reuse"]["telemetry"]["initial_status"] = "weak"
        validate_reuse(row)
        row["reuse"]["telemetry"]["initial_status"] = "supported"
        with self.assertRaisesRegex(RuntimeError, "primary assessment"):
            validate_reuse(row)

    def test_timing_repeats_are_not_independent_trials(self):
        self.assertEqual(spaced_sample(list(range(24))), list(range(0, 24, 2)))
        rows = [sample(), sample()]
        rows[0]["fast"].update(ms=3, hit=True)
        rows[1]["fast"]["ms"] = 11
        stats = report(rows, {}, True, False)
        self.assertEqual(stats["overall"]["fast"]["retrieval_count"], 2)
        self.assertEqual(
            stats["paired"]["default to fast"], {"median_delta_ms": -3, "faster": 1}
        )
        pairs = compare(rows, "default", "fast", False)
        self.assertEqual((pairs["wins"], pairs["losses"]), (1, 0))
