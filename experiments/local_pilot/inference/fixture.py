"""Public synthetic v1 handshake and retry fixture. No sockets or model required."""

import json
import tempfile

from .worker import Generated, PilotWorker, Request


def fixture(directory):
    calls = 0

    def generate(_):
        nonlocal calls
        calls += 1
        return Generated("synthetic-value", 8, 2)

    config = {
        "dataset": "synthetic",
        "scope": "demo",
        "model_revision": "fixture-v1",
        "generate": generate,
    }
    worker = PilotWorker(directory, **config)
    request = Request(
        "extract",
        "synthetic input",
        "source:v1",
        context_version="fixture:v1",
        settings={"seed": 42, "max_tokens": 16},
    )
    envelope = worker.envelope("fixture-job", request)
    worker.submit("fixture-job", request, envelope=json.loads(json.dumps(envelope)))
    result = worker.pull(validate=lambda s: s == "synthetic-value")
    worker.close()  # lose the reply before acknowledgement
    restarted = PilotWorker(directory, **config)
    recovered = restarted.receipt("fixture-job")
    if recovered != result or not restarted.acknowledge(recovered) or restarted.acknowledge(result):
        raise RuntimeError("completion replay failed")
    warm = restarted.run("fixture-repeat", request, validate=lambda s: s == "synthetic-value")
    if calls != 1 or not warm.cache_hit or warm.result_ref != recovered.result_ref:
        raise RuntimeError("cache repeat failed")
    restarted.acknowledge(warm)
    restarted.close()
    return {
        "job": envelope,
        "receipt": recovered.envelope(),
        "generated": calls,
        "warm_hit": warm.cache_hit,
        "duplicate_acknowledgements_applied": 0,
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        print(json.dumps(fixture(root), indent=2))
