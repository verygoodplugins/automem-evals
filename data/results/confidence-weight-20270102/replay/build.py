"""Rebuild the January 2 public CPU lab inputs offline in a new directory."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[3] / "experiments"
sys.path[:0] = [str(EXP / "original_index_eval"), str(EXP / "controlled")]
from locomo_adapter import build
from longmemeval import select

# The lab input scanner excluded these histories before category selection.
EXCLUDED = {"71017276", "gpt4_1d4ab0c9", "gpt4_2312f94c", "c7cf7dfd"}


def load(root, dataset, sha):
    raw = (root / dataset).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"Different release of {dataset}")
    return json.loads(raw)


def fixture(out, name, histories):
    groups, key = [], []
    for i, (scope, docs, probes) in enumerate(histories):
        tags = [f"bench:conf{i}"]
        queries = []
        for qid, kind, query, gold in probes:
            key.append([scope, qid, kind, sorted(list(docs).index(k) for k in gold)])
            queries.append(dict(query=query, tags=tags, tag_mode="all", tag_match="exact",
                                limit=10, state_mode="history"))
        turns = [["2026-01-01T00:00:00+00:00", t.strip()] for t in docs.values()]
        groups.append(dict(turns=turns, queries=queries, tags=tags))
    loc = name == "locmain"
    passes = ["offline", "high", "flat"] if loc else ["offline", "flat"]
    payload = dict(groups=groups, dataset="loc" if loc else "long", mode="offline",
                   passes=passes, days=1, questions=len(key))
    (out / f"{name}.json").write_bytes(json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")).encode())
    (out / f"{name}.key").write_text(json.dumps(key), encoding="utf-8")


def main(root, out):
    out.mkdir()
    shutil.copyfile(EXP / "lifecycle90/projects.json", out / "life.json")
    shutil.copyfile(HERE / "worker.py", out / "worker.py")
    for patch, base, target in [("life", EXP / "lifecycle90/pilot.py", "life.py"),
                                ("loc", HERE / "worker.py", "loc_worker.py")]:
        subprocess.run(["patch", "-s", "-o", str(out / target), str(base)],
                       input=(HERE / f"{patch}.patch").read_bytes(), check=True)
    loc = load(root, "locomo/data/locomo10.json",
               "79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4")
    samples = [s["sample_id"] for s in loc]
    docs, queries, _ = build(loc, samples=samples)
    histories = []
    for scope in samples:
        texts = {d["id"]: d["original_content"] for d in docs if d["scope"] == scope}
        probes = [(q["id"], q["category"], q["text"], q["expected"])
                  for q in queries if q["scope"] == scope]
        histories.append((scope, texts, probes))
    fixture(out, "locmain", histories)

    rows = load(root, "longmemeval/data/longmemeval_s_cleaned.json",
                "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442")
    eligible = [r for r in rows if r["question_id"] not in EXCLUDED]
    histories = []
    for kind, _, q, docs, _, gold in select(eligible, 10):
        qid, = [r["question_id"] for r in eligible if r["question"] == q
                and set(r["answer_session_ids"]) == gold and not r["question_id"].endswith("_abs")]
        histories.append((qid, docs, [(qid, kind, q, gold)]))
    for i in range(6):
        fixture(out, f"long{i}off", histories[10*i:10*i+10])

    with (HERE.parent / "jobs.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = row["name"]
            script = {"life": "life.py", "locmain": "loc_worker.py"}.get(name, "worker.py")
            for path, field in [(script, "script_sha256"), (name + ".json", "fixture_sha256")]:
                if hashlib.sha256((out / path).read_bytes()).hexdigest() != row[field]:
                    raise ValueError(f"Replay input mismatch for {path}")
            print(name, script, "verified")


if __name__ == "__main__":
    main(*(Path(p).resolve() for p in sys.argv[1:]))
