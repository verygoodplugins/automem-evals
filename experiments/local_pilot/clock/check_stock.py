"""Cross-check clock controls against a local, pinned AutoMem Git object."""

import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

PIN = "db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb"
FILES = (
    "automem/__init__.py",
    "automem/config.py",
    "automem/utils/__init__.py",
    "automem/utils/time.py",
    "automem/consolidation/runtime_helpers.py",
    "consolidation.py",
)


def verify_against_stock(repo):
    """Run only the pinned code with no site packages, service config or dotenv."""
    with tempfile.TemporaryDirectory(prefix="automem-clock-") as root:
        for path in FILES:
            dest = Path(root) / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(
                subprocess.check_output(["git", "-C", str(repo), "show", f"{PIN}:{path}"])
            )
        (Path(root) / "dotenv.py").write_text("def load_dotenv(*args, **kwargs): return False\n")
        code = (
            "import sys, json; sys.path[:0] = sys.argv[1:]; "
            "from clock.check_stock import _check; print(json.dumps(_check()))"
        )
        return json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-BIS",
                    "-c",
                    code,
                    root,
                    str(Path(__file__).resolve().parents[1]),
                ],
                cwd=root,
                env={},
            )
        )


def _check():
    # Imported in a disposable subprocess, never in the caller's environment.
    import consolidation as stock
    from automem import config
    from automem.consolidation.runtime_helpers import (
        apply_scheduler_overrides,
        load_control_record,
    )

    from . import Clock, Settings
    from .model import JOBS, instant
    from .trial import START, at, scenario

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    def bootstrap(sql, params):
        if not all(f"coalesce(c.{field}, $now)" in sql for field in fields.values()):
            raise RuntimeError("bootstrap contract changed")
        return [[{field: params["now"] for field in fields.values()}]]

    tick = config.CONSOLIDATION_TICK_SECONDS
    intervals = {k: getattr(config, f"CONSOLIDATION_{k.upper()}_INTERVAL_SECONDS") for k in JOBS}
    threshold = config.CONSOLIDATION_DECAY_IMPORTANCE_THRESHOLD
    if (
        Settings(
            tick=tick,
            **intervals,
            threshold=threshold,
            rate=config.CONSOLIDATION_BASE_DECAY_RATE,
            weight=config.SEARCH_WEIGHT_RELEVANCE,
        )
        != Settings()
    ):
        raise RuntimeError("simulator defaults drifted")
    schedule = []

    def record(mode, dry_run, decay_threshold=None):
        if dry_run or (mode == "decay" and decay_threshold != threshold):
            raise RuntimeError("scheduler lost the threshold")
        schedule.append([now.isoformat(), mode])
        return {}

    stock.datetime = Frozen
    scheduler = stock.ConsolidationScheduler(SimpleNamespace(consolidate=record))
    apply_scheduler_overrides(
        scheduler, **{k + "_interval_seconds": v for k, v in intervals.items()}
    )
    now = START + timedelta(seconds=tick)
    fields = config.CONSOLIDATION_TASK_FIELDS
    graph = SimpleNamespace(query=lambda sql, p: SimpleNamespace(result_set=bootstrap(sql, p)))
    control = load_control_record(
        graph,
        logger=stock.logger,
        control_label="Control",
        control_node_id="test",
        task_fields=fields,
        utc_now_fn=lambda: now.isoformat(),
    )
    for name in JOBS:
        scheduler.schedules[name]["last_run"] = instant(control[fields[name]])
    end = START + timedelta(days=30, seconds=tick)
    while now <= end:
        scheduler.run_scheduled_tasks(decay_threshold=threshold)
        now += timedelta(seconds=tick)

    def verify_scores(clock, job):
        nonlocal checked
        if job != "decay":
            return
        degrees = Counter(mid for a, b, _ in clock.edges for mid in (a, b))
        scorer = stock.MemoryConsolidator(None, base_decay_rate=clock.settings.rate)
        scorer._get_relationship_count = degrees.__getitem__
        for m in clock.graph.values():
            if m.archived or m.importance is None or m.importance < threshold:
                continue
            row = {k: getattr(m, k) for k in ("id", "timestamp", "importance", "last_accessed")}
            if scorer.calculate_relevance_score(row, clock.now) != m.relevance_score:
                raise RuntimeError("stored score differs from pinned calculation")
            checked += 1

    results = {}
    for rate in (0.005, 0.01, 0.02):
        checked = 0
        clock = Clock(
            at(0), scenario(30, 500), settings=Settings(rate=rate), after_job=verify_scores
        )
        clock.advance(end.isoformat())
        if schedule != clock.history or checked != clock.affected["scored"] or not checked:
            raise RuntimeError("jobs or score counts differ from reference")
        results[str(rate)] = checked
    return {"revision": PIN, "jobs_per_arm": len(schedule), "scores_checked": results}


if __name__ == "__main__":
    print(json.dumps(verify_against_stock(sys.argv[1]), indent=2))
