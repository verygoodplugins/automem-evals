"""Reproduce the writer's chronological input without project keys, queries or links."""

import hashlib
import json
from pathlib import Path

import path_cases
import pilot


def opaque(key):
    return hashlib.sha256(("notes-v1/" + key).encode()).hexdigest()[:6]


def batches(projects):
    seen = {}
    for day in pilot.DAYS:
        docs, _, retired, _ = path_cases.events(projects, "dev", day)
        batch = {opaque(k): v["content"] for k, v in docs.items()}
        assert len(batch) == len(docs) and not seen.keys() & batch.keys()
        seen.update(batch)
        yield {
            "day": day,
            "retired": sorted(map(opaque, retired)),
            "new": dict(sorted(batch.items())),
        }


if __name__ == "__main__":
    projects = json.loads(Path(__file__).with_name("paths.json").read_text())["dev"]
    for row in batches(projects):
        print(json.dumps(row))
