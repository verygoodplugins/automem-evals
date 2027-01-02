"""Verify job identity and reconstruct question-level evidence from VPS results."""
import csv
import hashlib
import json
from pathlib import Path
import sys

from archive import historical_rows

HERE = Path(__file__).resolve().parent
MODES = ("current", "zero", "explicit")
REV = "ff5414d0f7edeb53d0d569e5b866b61940f9ca3e"


def read(path):
    return json.loads(path.read_bytes())


def rows(folder, job):
    base = folder / (job["topic"] + "mixed")
    data = read(base.with_suffix(".result"))
    metrics, receipt = data["metrics"], data["receipt"]
    assert receipt["state"] == "passed" and receipt["cleaned"]
    assert receipt["id"] == job["job"] and receipt["sha"] == REV
    for field in ("fixture_sha256", "script_sha256"):
        assert receipt[field] == job[field]
    assert metrics["model"] == "BAAI/bge-small-en-v1.5" and metrics["classifier"] == "gpt-6-luna"
    assert metrics["fallback_embeddings"] == 0 and metrics["queries"] == 25
    assert metrics["writes"] == int(job["writes"])
    assert metrics["type_sources"] == dict(luna=int(job["luna"]), rules=int(job["rules"]),
                                           reflection=int(job["caller"]))
    assert metrics["explicit_inputs"] == metrics["touched"] == int(job["caller"])
    assert metrics["mask"]["masked"] and metrics["mask"]["retained_nonzero"]
    fixture = base.with_suffix(".json").read_bytes()
    if hashlib.sha256(fixture).hexdigest() != receipt["fixture_sha256"]:
        raise ValueError(f"{base.name} fixture differs from the recorded VPS input")
    groups = json.loads(fixture)["groups"]
    queue = [i for i, g in enumerate(groups) for _ in g["queries"]]
    keys = read(base.with_suffix(".key"))
    assert len(keys) == 25 and sum(q["probe"] == "OperationTrace" for q in keys) == 5
    for q, trial, i in zip(keys, metrics["runs"], queue, strict=True):
        assert q["group"] == i
        gold, caller = set(q["gold"]), dict(groups[i]["insights"])
        assert gold and gold.isdisjoint(caller)
        if not caller:
            assert trial["zero"][::2] == trial["explicit"][::2]
        if q["probe"] == "OperationTrace":
            continue
        row = dict(cohort=job["cohort"], topic=job["topic"], history=i, task=q["task"],
                   probe=q["probe"], sources=len(gold), caller=len(caller))
        for mode in MODES:
            rank, ms, scores = trial[mode]
            assert 0 < len(rank) == len(set(rank)) == len(scores) <= 10
            assert 0 <= min(rank) <= max(rank) < len(groups[i]["turns"])
            early, all_hits = gold.intersection(rank[:5]), gold.intersection(rank)
            values = dict(first=int(rank[0] in gold), sources5=len(early), any5=int(bool(early)),
                          any10=int(bool(all_hits)), all10=int(all_hits == gold),
                          caller_rank=next((x for x, v in enumerate(rank, 1) if v in caller), 0),
                          low_rank=next((x for x, v in enumerate(rank, 1) if caller.get(v) == 0.3), 0),
                          ms=ms)
            row.update({mode + "_" + field: v for field, v in values.items()})
        row["caller_changes_top10"] = int(trial["zero"][0] != trial["explicit"][0])
        yield row


def main(folder):
    with (HERE / "jobs.csv").open(encoding="utf-8") as f:
        results = [r for job in csv.DictReader(f) for r in rows(folder, job)]
    expected = list(historical_rows("questions"))
    assert [{k: str(v) for k, v in r.items()} for r in results] == expected
    assert len(results) == 160
    for mode in MODES:
        print(mode, {k: sum(q[mode + "_" + k] for q in results)
                     for k in ("first", "sources5", "any5", "any10", "all10")})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    main(Path(sys.argv[1]))
