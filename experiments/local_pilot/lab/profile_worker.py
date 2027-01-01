"""One disposable annual replay with cumulative, non-overlapping wall times."""

from collections import Counter
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter


class Profile:
    def __init__(self):
        self.start = perf_counter()
        self.seconds = Counter()
        self.calls = Counter()
        self.snapshots = []
        self.pairs = 0

    def timed(self, name, fn, *args, **kwargs):
        start = perf_counter()
        result = fn(*args, **kwargs)
        self.seconds[name] += perf_counter() - start
        self.calls[name] += 1
        return result

    def checkpoint(self, shadow, count):
        self.pairs += count
        passes = shadow.counts["decay_passes"]
        if self.pairs != shadow.counts["score_pairs"] or self.calls["readback"] != passes:
            raise RuntimeError("Readback coverage diverged")
        if passes % 30 and passes != 364:
            return
        times = self.seconds.copy()
        times["sync"] = shadow.timing["sync"]
        times["scoring"] = (shadow.timing["grouped_decay"]
                            - times["graph_write"] - times["vector_write"])
        elapsed = perf_counter() - self.start
        times["other"] = elapsed - sum(times.values())
        if min(times.values()) < 0:
            raise RuntimeError("Overlapping timers")
        row = dict(passes=passes, pairs=self.pairs, elapsed=round(elapsed, 4),
                   **{key: round(value, 4) for key, value in times.items()})
        self.snapshots.append(row)
        print("PROGRESS", json.dumps(row), flush=True)


class TimedGraph:
    def __init__(self, graph, profile):
        self.graph = graph
        self.profile = profile

    def query(self, query, *args, **kwargs):
        if "SET m.relevance_score = u.score" in query:
            return self.profile.timed("graph_write", self.graph.query, query, *args, **kwargs)
        return self.graph.query(query, *args, **kwargs)


class TimedVectors:
    def __init__(self, client, profile):
        self.client = client
        self.profile = profile

    def __getattr__(self, key):
        return getattr(self.client, key)

    def group_equal_scores(self, operations):
        """Only for this single-writer fixture with one score update per point."""
        self.profile.calls["grouped_batches"] += 1
        groups = {}
        seen = set()
        for op in operations:
            update = op.set_payload
            if (not update.points or len(update.points) != 1
                    or set(update.payload) != {"relevance_score"}
                    or any(getattr(update, field, None) is not None
                           for field in ("key", "filter", "shard_key"))):
                raise ValueError("Expected one unfiltered score update")
            point = update.points[0]
            score = update.payload["relevance_score"]
            if point in seen or type(score) is not float or not math.isfinite(score):
                raise ValueError("Repeated point or invalid score")
            seen.add(point)
            # Exact binary equality. Do not round nearby scores to gain matches.
            groups.setdefault(score.hex(), []).append(op)

        result = []
        for items in groups.values():
            first = items[0]
            if len(items) == 1:
                result.append(first)
                continue
            targets = [item.set_payload.points[0] for item in items]
            payload = first.set_payload
            result.append(type(first)(set_payload=type(payload)(
                points=targets, payload=payload.payload
            )))
        return result

    def batch_update_points(self, collection, operations, **kwargs):
        replies = self.profile.timed("vector_write", self.client.batch_update_points,
                                     collection, operations, **kwargs)
        self.profile.calls["operations"] += len(operations)
        self.profile.calls["points"] += sum(len(op.set_payload.points) for op in operations)
        return replies


def execute(files, fixture):
    if (os.environ["AUTOMEM_REVISION"] != fixture["product"]
            or json.loads(Path("/fixture.json").read_text()) != fixture):
        raise RuntimeError("Wrong revision or fixture")
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        root = Path(directory)
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        sys.path.insert(0, directory)
        import annual
        from experiments.local_pilot import campaign, store_shadow
        from importlib.metadata import version

        annual.require((annual.PRODUCT, annual.ANNUAL) == (fixture["product"], fixture["pilot"]),
                       "Annual pins changed")
        profile = Profile()
        original_arm = campaign.run_arm
        original_read = annual.readback

        class MeasuredShadow(store_shadow.Shadow):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.graph = TimedGraph(self.graph, profile)
                self.client = TimedVectors(self.client, profile)
                self.graph.shadow = self

        def arm(*args, warm, **kwargs):
            if warm:
                return original_arm(*args, warm=True, **kwargs)
            print("PROGRESS cold reference", flush=True)
            result = profile.timed("cold", original_arm, *args, warm=False, **kwargs)
            print("PROGRESS cold complete", round(profile.seconds["cold"], 3), flush=True)
            return result

        def readback(graph, *args):
            count = profile.timed("readback", original_read, graph, *args)
            profile.checkpoint(graph.shadow, count)
            return count

        # Process-local hooks. The pinned replay still performs all its own checks.
        store_shadow.Shadow = MeasuredShadow
        campaign.run_arm = arm
        annual.readback = readback
        result = annual.replay(root, (6379, 6333))
        elapsed = perf_counter() - profile.start
        annual.validate("annual", result)
        annual.require(profile.calls["cold"] == 1 and profile.calls["readback"] == 364
                       and profile.calls["graph_write"] == profile.calls["vector_write"] > 0
                       and profile.calls["grouped_batches"] in (0, profile.calls["vector_write"])
                       and 0 < profile.calls["operations"] <= profile.calls["points"]
                       and profile.calls["points"] == profile.pairs == result["verified"], "Missing timing samples")
        print("RESULT", json.dumps(dict(
            fixture=fixture, result=result, calls=profile.calls, snapshots=profile.snapshots,
            group_equal=bool(profile.calls["grouped_batches"]),
            elapsed_s=elapsed, qdrant_client=version("qdrant-client"), falkordb=version("falkordb"),
        ), allow_nan=False))
