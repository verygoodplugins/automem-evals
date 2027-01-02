"""Read the two historical replay tables without tracking new generated output."""

import csv
import hashlib
import io
import os
import subprocess
from pathlib import Path

SNAPSHOT = "2116820a7980da35c15c44fadeb9dcac7a1f459c"
RESULTS = Path(__file__).resolve().parents[1]
TABLES = {
    "classes": (
        "luna-holdout-20270101/classes.csv",
        "a4c1adebabc5e6d6cf7a22f9b3916ff66b4f23e80eea7aeebbf7e66103d3d7f7",
    ),
    "questions": (
        "luna-confidence-20270102/questions.csv",
        "428cd5c971aea86e5147bf14bd5ea5857629fc12f2b4ee6d72b1f5ef535d39ea",
    ),
}


def historical_rows(table):
    path, digest = TABLES[table]
    spec = f"{SNAPSHOT}:data/results/{path}"
    try:
        raw = subprocess.check_output(
            ["git", "show", spec],
            cwd=RESULTS,
            stderr=subprocess.PIPE,
            # Also block transports on older Git versions that ignore the lazy-fetch switch.
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Cannot read the local replay snapshot. For a shallow clone run git fetch origin {SNAPSHOT}. "
            f"For a partial clone prefetch this table with git show {spec} > /dev/null."
        ) from exc
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{path} differs from the original replay table")
    return csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
