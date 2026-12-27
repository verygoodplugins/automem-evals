"""Reproducible, synthetic lifecycle workload with an offline result-cache control.

The permit task uses deterministic extractive fixtures, never a network model.
For product decay costs add --stores through run_campaign.sh on an existing warm cache.
"""

import argparse
import json
import platform
import re
import resource
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

from .briefing import RATES, digest, require
from .clock import run_trial, verify_parity
from .inference import Generated, PilotWorker, Request


def generate(request):
    """Fixed fixture with no model or tokenizer. No labels enter the reader."""
    data = json.loads(request.prompt)
    if request.operation == "extract":
        answer = data["content"].partition("The permit reference is ")[2].rstrip(".")
    elif request.operation == "reader":
        prefix = data["query"].partition(" permit reference?")[0] + "."
        answer = next(
            (
                s.partition("The permit reference is ")[2].rstrip(".")
                for s in data["quotes"]
                if s.startswith(prefix)
            ),
            "UNKNOWN",
        )
    else:
        raise ValueError("unexpected operation")
    return Generated(answer, 0, 0)


class Fixture:
    def __init__(self, path, *, warm=False):
        self.counter = Counter()
        self.timing = Counter()
        self.prefix = uuid.uuid4().hex

        def run(request):
            self.counter["new"] += 1
            require(not warm, "unexpected cold request in warmed comparison")
            return generate(request)

        self.worker = PilotWorker(
            path,
            dataset="fictional-orchards",
            scope="campaign-v1",
            model_revision="extractive-fixture-v1",
            generate=run,
        )

    def invoke(self, operation, data, now):
        start = time.perf_counter()
        request = Request(
            operation=operation,
            prompt=json.dumps(data, sort_keys=True),
            source_revision=digest(data),
            time_inputs={"at": now},
            settings={"seed": 42},
            context_version="permit-v1",
        )
        job = f"{self.prefix}-{operation}-{self.counter[operation]}"
        receipt = self.worker.run(
            job,
            request,
            validate=lambda text: bool(re.fullmatch(r"O-\d{5}|DRAFT-\d+|UNKNOWN", text)),
        )
        require(receipt.request_digest == self.worker.request_digest(request), "receipt mismatch")
        require(self.worker.acknowledge(receipt), "duplicate application")
        self.counter[operation] += 1
        self.counter["hits"] += int(receipt.cache_hit)
        self.timing[operation] += time.perf_counter() - start
        return receipt

    def enrich(self, event):
        receipt = self.invoke("extract", event, event["available_at"])
        require(receipt.text in event["content"], "extraction lost its source span")
        return receipt.envelope()

    def evaluate(self, now, request, hits):
        # The clock has already frozen its read-only results. No labels, score
        # features, future records or surrounding conversation reach the reader.
        data = {"query": request["query"], "quotes": [row["content"] for row in hits]}
        receipt = self.invoke("reader", data, now)
        start = time.perf_counter()
        required = request["labels"]["required_facts"]
        if required:
            self.counter["supported"] += int(
                receipt.text in required and any(receipt.text in s for s in data["quotes"])
            )
        else:
            self.counter["abstained"] += int(receipt.text == "UNKNOWN")
        self.timing["exact_judge"] += time.perf_counter() - start


def run_arm(path, rate, days, memories, warm, store=None):
    start = time.perf_counter()
    cache = Fixture(path, warm=warm)
    result = run_trial(
        days=days,
        memories=memories,
        rate=rate,
        worker=cache.enrich,
        on_probe=cache.evaluate,
        after_job=store,
    )
    if store:
        result["stores"] = store.finish()
    expected = result["event_counts"]
    require(
        cache.counter["extract"] == expected["create"] + expected.get("edit", 0)
        and cache.counter["reader"] == expected["probe"],
        "incomplete work",
    )
    ledger = cache.worker.stats()
    cache.worker.close()
    require(
        ledger["submitted"] == ledger["acknowledged"]
        and not ledger["failed"]
        and not ledger["pending"],
        "incomplete ledger",
    )
    result["cache"] = dict(cache.counter)
    result["ledger_total"] = ledger
    result["callback_s"] = dict(cache.timing)
    result["arm_s"] = time.perf_counter() - start
    return result


def compare(reference, result):
    for key in (
        "settings",
        "jobs",
        "event_counts",
        "affected",
        "evidence_checks",
        "graph_digest",
        "vector_digest",
        "evidence_digest",
        "rank_digest",
    ):
        require(reference[key] == result[key], f"{key} diverged on repeat")
    require(result["cache"].get("new", 0) == 0, "repeat generated output")


def usage():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "process_cpu_s": time.process_time(),
        "process_peak_mib": round(rss / (1024**2 if sys.platform == "darwin" else 1024), 2),
    }


def trial(root, days, memories, *, stores=None):
    """Persist only a completed trial. Keep ledger and run files outside Git."""
    path = root / f"{days}d-{memories}"
    baseline_path = path / "cold.json"
    initial_cpu = time.process_time()
    start = time.perf_counter()
    parity = verify_parity()
    if stores:
        from .store_shadow import Shadow

        cold = json.loads(baseline_path.read_text())
        require(parity["fingerprint"] == cold["parity"]["fingerprint"], "fixture changed")
    else:
        require(not path.exists(), "choose a new run directory for cold preparation")
        cold = None
    report = {
        "schema_version": 1,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "mode": "store_repeat" if stores else "cold",
        "parity": parity,
        "arms": [],
        "generative_requests": 0,
        "paid_usd": 0,
        "tokenizer": None,
    }
    for i, rate in enumerate(RATES):
        store = Shadow(*stores, memories=memories) if stores else None
        row = run_arm(path, rate, days, memories, warm=bool(stores) or i > 0, store=store)
        if stores:
            compare(cold["arms"][i], row)
        report["arms"].append(row)
        print(f"{days}d rate {rate} finished in {row['arm_s']:.2f}s", flush=True)
    require(
        len({a["graph_digest"] for a in report["arms"]}) == len(RATES),
        "rate control did not change replay",
    )
    report.update(usage(), wall_s=time.perf_counter() - start)
    report["process_cpu_s"] -= initial_cpu
    output = "stores" if stores else "cold"
    (path / f"{output}.json").write_text(json.dumps(report, indent=2) + "\n")
    if stores:
        return
    start = time.perf_counter()
    initial_cpu = time.process_time()
    repeat = dict(report, mode="warm", arms=[])
    for rate, reference in zip(RATES, report["arms"], strict=True):
        row = run_arm(path, rate, days, memories, warm=True)
        compare(reference, row)
        repeat["arms"].append(row)
    repeat.update(usage(), wall_s=time.perf_counter() - start)
    repeat["process_cpu_s"] -= initial_cpu
    (path / "warm.json").write_text(json.dumps(repeat, indent=2) + "\n")
    edited = Fixture(path)
    event = {
        "id": "note-0",
        "content": "Changed permit. The permit reference is O-91919.",
        "available_at": parity["restart_at"],
    }
    edited.enrich(event)
    edited.enrich(event)
    edited.worker.close()
    require(edited.counter["new"] == edited.counter["hits"] == 1, "edit cache control")
    (path / "changed.json").write_text(json.dumps(dict(edited.counter)) + "\n")
    print(f"{days}d cold {report['wall_s']:.2f}s warm {repeat['wall_s']:.2f}s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--stores",
        type=int,
        nargs=2,
        metavar=("GRAPH_PORT", "VECTOR_PORT"),
        help="internal, pass only through run_campaign.sh",
    )
    parser.add_argument("--short", action="store_true")
    args = parser.parse_args()
    trial(args.directory, 30, 500, stores=args.stores)
    if not args.short:
        trial(args.directory, 365, 5000, stores=args.stores)


if __name__ == "__main__":
    main()
