"""Opt-in synthetic idle/contended first-token probes. Never contacts AutoHub."""

import argparse
import json
import statistics
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from .resident import ResidentQwen, _idle, _resident, _stream
from .worker import Deferred, PilotWorker, Request


def probe():
    qwen = ResidentQwen()
    # A short, fixed interactive proxy. Vary only the background timing.
    interactive = "Return only the word blue."
    background = Request(
        "reader",
        "List the numbers 1 to 15 separated by spaces, with no other text.",
        "probe-v1",
        settings=qwen.settings,
    )
    values = {"idle": [], "overlap": []}
    durations = {"idle": [], "overlap": []}
    yielded = 0

    def foreground(label):
        start = time.monotonic()
        result = _stream(interactive, qwen.settings, background=False)
        if result.text.strip().lower() != "blue":
            raise ValueError("unexpected synthetic answer")
        durations[label].append(time.monotonic() - start)
        values[label].append(result.ttft_s)

    with tempfile.TemporaryDirectory() as directory:
        worker = PilotWorker(
            directory,
            dataset="synthetic",
            scope="probe",
            generate=qwen,
            model_revision=qwen.model_revision,
        )
        check = Request("reader", interactive, "probe-v1", settings=qwen.settings)
        before = time.monotonic()
        cold = worker.run("prepare", check, validate=lambda text: text.strip().lower() == "blue")
        cold_s = time.monotonic() - before
        start = time.monotonic()
        repeat = worker.run("repeat", check, validate=lambda text: text.strip().lower() == "blue")
        warm_s = time.monotonic() - start
        if not repeat.cache_hit or repeat.result_ref != cold.result_ref:
            raise RuntimeError("complete-output cache miss")

    with ThreadPoolExecutor(max_workers=1) as pool:
        for i in range(5):
            for label in ["idle", "overlap"] if i % 2 == 0 else ["overlap", "idle"]:
                if label == "idle":
                    qwen._admit()
                    foreground(label)
                    continue
                work = []

                def start_foreground(work=work):
                    _idle(active=1)
                    work.append(pool.submit(foreground, "overlap"))

                try:
                    qwen._background(background, first_token=start_foreground)
                except Deferred as exc:
                    if not work or str(exc) != "yielded to another request":
                        raise
                    yielded += 1
                if not work:
                    raise RuntimeError("no synthetic overlap")
                work.pop().result(timeout=10)
                time.sleep(0.35)
                _resident()
                _idle()

    def medians(samples):
        return {key: round(statistics.median(value) * 1000, 2) for key, value in samples.items()}

    return {
        "revision": qwen.model_revision,
        "pairs": len(values["overlap"]),
        "ttft_ms": medians(values),
        "total_ms": medians(durations),
        "yielded": yielded,
        "max_ttft_ms": {name: round(max(v) * 1000, 2) for name, v in values.items()},
        "cache_cold_ms": round(cold_s * 1000, 2),
        "cache_warm_ms": round(warm_s * 1000, 2),
        "warm_generations": 0,
        "prompt_tokens": cold.prompt_tokens,
        "completion_tokens": cold.completion_tokens,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resident-synthetic-only", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(probe(), indent=2))
