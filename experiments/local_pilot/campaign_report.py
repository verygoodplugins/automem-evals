"""Verify matching cold, warm and store runs and print synthetic aggregates only."""

import argparse
import json
from pathlib import Path

from .briefing import RATES, require
from .campaign import compare
from .clock.model import DAY, JOBS


def checked(runs, days, memories):
    """Refuse a partial, divergent or incorrectly scheduled workload."""
    cold, warm, stores = runs
    for run, mode in zip(runs, ("cold", "warm", "store_repeat"), strict=True):
        require(run["mode"] == mode and run["schema_version"] == 1, "wrong campaign mode or schema")
        require(run["parity"] == cold["parity"], "reference fingerprint changed")
        require(tuple(row["rate"] for row in run["arms"]) == RATES, "unexpected policy order")
        require(run["generative_requests"] == run["paid_usd"] == 0, "unexpected model work")
    for first, again, db in zip(cold["arms"], warm["arms"], stores["arms"], strict=True):
        compare(first, again)
        compare(first, db)
        require(db["days"] == days and db["memories"] == memories, "wrong horizon or size")
        require(db["event_counts"]["create"] == memories, "missing source events")
        settings = db["settings"]
        expected = {
            k: (days * DAY - settings["tick"]) // settings[k] if settings[k] else 0 for k in JOBS
        }
        require(db["jobs"] == expected, "missing or extra maintenance")
        counts = db["stores"]["counts"]
        require(counts["decay_passes"] == expected["decay"], "store pass count mismatch")
        require(counts["score_pairs"] == db["affected"]["scored"], "missed grouped scores")
        require(counts["final_pairs_verified"] == db["vectors"], "incomplete readback")
        require(counts["max_graph_error"] < 1e-12, "graph readback outside tolerance")
        for arm in (first, again, db):
            ledger = arm["ledger_total"]
            require(
                ledger["pending"] == ledger["failed"] == arm["pending_events"] == 0,
                "incomplete worker or event queue",
            )
            require(
                ledger["submitted"] == ledger["completed"] == ledger["acknowledged"],
                "unconsumed work",
            )
            stats = arm["cache"]
            events = arm["event_counts"]
            require(
                stats["extract"] == events["create"] + events.get("edit", 0)
                and stats["reader"] == events["probe"],
                "missing fixture operation",
            )
            require(
                stats["hits"] + stats.get("new", 0) == stats["extract"] + stats["reader"],
                "unaccounted worker calls",
            )
            require(
                ledger["acknowledged"] >= stats["extract"] + stats["reader"]
                and ledger["hits"] + ledger["generated"] == ledger["acknowledged"],
                "missing ledger receipts",
            )
            evidence = arm["evidence_checks"]
            require(
                stats["supported"] == evidence["answerable"]
                and stats["abstained"] == evidence["unanswerable"]
                and stats["reader"] == evidence["answerable"] + evidence["unanswerable"],
                "permit reader control failed",
            )
    return stores


def seconds(values):
    return {key: round(value, 6) for key, value in values.items()}


def report(root, days, memories):
    folder = root / f"{days}d-{memories}"
    runs = [
        json.loads((folder / f"{mode}.json").read_text()) for mode in ("cold", "warm", "stores")
    ]
    stores = checked(runs, days, memories)
    edits = json.loads((folder / "changed.json").read_text())
    require(edits["new"] == edits["hits"] == 1, "changed request control failed")
    first = stores["arms"][0]
    return {
        "days": days,
        "sources_created": memories,
        "seed": first["seed"],
        "events_per_policy": first["event_counts"],
        "jobs_per_policy": first["jobs"],
        "modes": {
            run["mode"]: {
                "wall_s": round(run["wall_s"], 3),
                "python_cpu_s": round(run["process_cpu_s"], 3),
                "python_peak_mib": run["process_peak_mib"],
                "cache_hits": sum(a["cache"]["hits"] for a in run["arms"]),
                "new_fixture_outputs": sum(a["cache"].get("new", 0) for a in run["arms"]),
            }
            for run in runs
        },
        "stored_policies": [
            {
                "rate": arm["rate"],
                "weight": arm["weight"],
                "arm_s": round(arm["arm_s"], 3),
                "store_s": seconds(arm["stores"]["timing_s"]),
                "clock_s": seconds(
                    {k: v for k, v in arm["timings_s"].items() if not k.startswith("after_")}
                ),
                "nested_callbacks_s": seconds(arm["callback_s"]),
                "maintenance": arm["affected"],
                "verification": arm["stores"]["counts"],
                "pending_events": arm["pending_events"],
                "pending_jobs": arm["ledger_total"]["pending"],
                "failed_jobs": arm["ledger_total"]["failed"],
                "mean_relevance": round(arm["mean_relevance"], 8),
                "probes": arm["evidence_checks"],
                "worker": arm["cache"],
            }
            for arm in stores["arms"]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--short", action="store_true")
    args = parser.parse_args()
    trials = [report(args.directory, 30, 500)]
    if not args.short:
        trials.append(report(args.directory, 365, 5000))
    print(
        json.dumps(
            {"schema": 1, "workload": "synthetic_one_hot_v1", "trials": trials},
            indent=2,
            allow_nan=False,
        )
    )
