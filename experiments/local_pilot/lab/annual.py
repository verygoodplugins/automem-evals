"""One fixed synthetic year. Loaded by the administrator-installed dispatcher."""
from contextlib import ExitStack
import json
import logging
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time

# The dispatcher starts this helper with -IB from the read-only installation.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capacity
from run import ANNUAL, PRODUCT, RELEASE, require, validate


def readback(graph, client, collection, expected):
    rows = graph.query(
        "MATCH (m:Memory) WHERE m.importance >= 0.3 AND "
        "(m.archived IS NULL OR m.archived=false) RETURN m.id, m.relevance_score"
    ).result_set
    require(len(rows) == len(expected) and {k for k, _ in rows} == expected.keys(),
            "Daily eligibility changed")
    for key, score in rows:
        require(abs(expected[key] - score) < 1e-12, "Graph score changed")
    keys = list(expected)
    for i in range(0, len(keys), 500):
        batch = keys[i:i+500]
        points = client.retrieve(collection, ids=batch, with_vectors=False,
                                 with_payload=["relevance_score"])
        require(len(points) == len(batch) and {p.id for p in points} == set(batch),
                "Missing or duplicate point")
        for p in points:
            require(abs(expected[p.id] - p.payload["relevance_score"]) < 1e-6,
                    "Vector score changed")
    return len(rows)


def replay(scratch, ports):
    from experiments.decay_batching.probe import Problems
    from experiments.local_pilot import campaign
    from experiments.local_pilot.store_shadow import Shadow, uid

    issues = Problems()
    logging.getLogger("consolidation").addHandler(issues)

    class CheckedShadow(Shadow):
        def __call__(self, engine, name):
            super().__call__(engine, name)
            if name == "decay":
                require(not issues.count, "Scorer logged a warning")
                expected = {uid(k): m.relevance_score for k, m in engine.graph.items()
                            if not m.archived and m.importance is not None and m.importance >= 0.3}
                self.counts["verified"] += readback(self.graph, self.client, self.name, expected)

    path = scratch / "fixture"
    require(not path.exists(), "Use a fresh fixture")
    args = (path, 0.01, 365, 5000)
    cold = campaign.run_arm(*args, warm=False)
    os.environ["PILOT_SHADOW"] = "127.0.0.1:%d,127.0.0.1:%d" % ports
    start = time.monotonic()
    row = campaign.run_arm(*args, warm=True, store=CheckedShadow(*ports, memories=5000))
    campaign.compare(cold, row)
    counts = row["stores"]["counts"]
    return dict(days=row["days"], rate=row["rate"], memories=row["memories"],
                jobs=row["jobs"], probes=row["event_counts"]["probe"],
                evidence=row["evidence_checks"], cache_hits=row["cache"]["hits"],
                supported=row["cache"]["supported"], abstained=row["cache"]["abstained"],
                passes=counts["decay_passes"], scored=counts["score_pairs"],
                verified=counts["verified"], final_pairs=counts["final_pairs_verified"],
                rank_digest=row["rank_digest"], replay_s=time.monotonic()-start)


def main(scratch):
    # Export immutable Git objects only. Never copy a working tree or a local cache.
    for repo, pin, paths in (
        ("automem", PRODUCT, ["automem", "consolidation.py"]),
        ("automem-evals", ANNUAL, ["experiments/local_pilot/" + p for p in
          ("clock", "inference", "briefing.py", "campaign.py", "store_shadow.py")]
          + ["experiments/decay_batching/probe.py"]),
    ):
        archive = scratch / (repo + ".tar")
        sp.check_call(["git", "-C", RELEASE / repo, "archive", "-o", archive, pin, "--", *paths])
        sp.check_call(["tar", "-xf", archive, "-C", scratch])
    sys.path.insert(0, str(scratch))

    def expired(*_):
        raise TimeoutError("Replay exceeded its time budget")

    signal.signal(signal.SIGALRM, expired)
    with ExitStack() as cleanup:
        ports = capacity.start(cleanup, prefix="annual")
        signal.alarm(14 * 60)
        try:
            result = replay(scratch, ports)
        finally:
            signal.alarm(0)
    validate("annual", result)
    (scratch / "annual.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
