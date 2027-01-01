"""Generate one self-contained diagnostic for automem-bench from public Git blobs."""

import argparse
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
LAB = "6b6d2b82efe5526a49dcff119c3e3c1023349247"
PILOT = "47af3cc38fac9a62c351710bf4b54f634a186908"
PRODUCT = "db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb"
MODULES = (
    "clock/__init__", "clock/model", "clock/engine", "clock/trial",
    "inference/__init__", "inference/worker", "briefing", "campaign", "store_shadow",
)


def source(pin, path):
    return subprocess.check_output(
        ["git", "-C", HERE, "show", f"{pin}:experiments/{path}.py"], text=True
    )


def endpoint(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected one occurrence of {before}")
    return text.replace(before, after)


def build(*, group_equal=False):
    files = {f"{name}.py": source(LAB, f"local_pilot/lab/{name}")
             for name in ("annual", "capacity", "run")}
    prefix = "experiments/local_pilot/"
    for name in MODULES:
        files[prefix + name + ".py"] = source(PILOT, "local_pilot/" + name)
    # The custom lab puts the stores on its private container network.
    files[prefix + "store_shadow.py"] = endpoint(
        files[prefix + "store_shadow.py"], 'host="127.0.0.1"', 'host="graph"'
    )
    files["experiments/decay_batching/probe.py"] = endpoint(
        source(PILOT, "decay_batching/probe"), "http://127.0.0.1:{port}", "http://vectors:{port}"
    )
    if group_equal:
        # Keep the original batch size, wait=True, and reply checks in Bulk.flush.
        probe = "experiments/decay_batching/probe.py"
        call = "replies = vectors.batch_update_points(self.collection_name, ops, wait=True)"
        if files[probe].count(call) != 1:
            raise ValueError("Unexpected grouped flush")
        files[probe] = files[probe].replace(
            call, "ops = vectors.group_equal_scores(ops)\n            " + call
        )
    script = (HERE / "profile_worker.py").read_text()
    fixture = dict(product=PRODUCT, pilot=PILOT, lab=LAB, days=365, memories=5000)
    return script + f"\nexecute({files!r}, {fixture!r})\n", json.dumps(fixture) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--group-equal", action="store_true",
                        help="combine exactly equal score updates within each vector batch")
    args = parser.parse_args()
    folder = args.destination
    worker, fixture = build(group_equal=args.group_equal)
    compile(worker, "trial.py", "exec")
    folder.mkdir()
    (folder / "trial.py").write_text(worker)
    (folder / "fixture.json").write_text(fixture)
