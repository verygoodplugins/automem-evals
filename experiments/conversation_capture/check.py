"""Audit the recorded actions, then build or verify a small active-state replay."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "writer_guidance"))
import replay
import score

TRACES = json.loads((HERE / "traces.json").read_text())
TASKS = json.loads((HERE / "sessions.json").read_text())


def audit():
    assert set(TRACES) == set("abcd")
    for lane, trace in TRACES.items():
        db = trace["db"]
        mem = db["memories"]
        edges = db["edges"]
        assert bool(db["inline"]) == (lane in "db")
        assert (
            mem["m1"]["retired"]
            and sum(bool(r.get("retired")) for r in mem.values()) == 1
        )
        pref, fix = [
            next(
                k for k, v in mem.items() if v["type"] == kind and not v.get("retired")
            )
            for kind in ("Preference", "Insight")
        ]
        assert ["m1", pref, "INVALIDATED_BY"] in edges and [
            "m5",
            fix,
            "LEADS_TO",
        ] in edges
        for service, target in zip(
            ("Haze", "Junco") if lane in "ad" else ("Wick", "Pylon"),
            ("m3", "m4"),
            strict=True,
        ):
            decision = next(
                k
                for k, v in mem.items()
                if v["type"] == "Decision" and service in v["content"]
            )
            assert [decision, target, "RELATES_TO"] in edges and [
                decision,
                "m2",
                "PREFERS_OVER",
            ] in edges
        counts = Counter()
        for s, session in enumerate(trace["calls"]):
            for i, (arg, result) in enumerate(session):
                counts[arg["action"]] += 1
                if arg["action"] == "store":
                    assert any(
                        d["action"] == "recall" and result["stored"] in ids
                        for d, ids in session[i + 1 :]
                    )
                if s == 2:
                    assert arg["action"] == "recall" and "m1" not in result
        print(lane, dict(counts), "links", len(edges))


def fixture():
    stores, links, required = {}, {}, {}
    questions = []
    for arm, lanes in [("current", "ac"), ("combined", "db")]:
        docs = {}
        pairs = []
        gold = []
        probes = []
        for p, lane in zip(("Marlin", "Kestrel"), lanes, strict=True):
            db = TRACES[lane]["db"]
            active = {k: v for k, v in db["memories"].items() if not v.get("retired")}
            for k, v in active.items():
                docs[p + k] = {
                    "content": v["content"],
                    "tags": v["tags"],
                    "importance": v.get("importance", 0.6),
                    "type": v["type"],
                }
            pairs.extend(
                [p + a, p + b, t]
                for a, b, t in db["edges"]
                if a in active and b in active
            )

            def source(kind, word="", p=p, active=active):
                return p + next(
                    k
                    for k, v in active.items()
                    if v["type"] == kind and word in v["content"]
                )

            decision = source("Decision", "Haze" if p == "Marlin" else "Wick")
            contact = p + "m3"
            fix = source("Insight")
            pref = source("Preference")
            topic = "recurring payments" if p == "Marlin" else "album exports"
            symptom = "duplicate charges" if p == "Marlin" else "export timeouts"
            practice = (
                "amounts in support notes" if p == "Marlin" else "paths in bug reports"
            )
            probes.extend(
                [
                    TASKS[p][2],
                    f"Who should I page for {topic} in {p}?",
                    f"How did {p} resolve {symptom}?",
                    f"What is the {p} convention for {practice}?",
                ]
            )
            gold.extend(
                [[decision, contact, fix, pref], [decision, contact], [fix], [pref]]
            )
        assert not questions or questions == probes
        questions = probes
        for name, edges in [(arm, pairs), (arm + "_plain", [])]:
            stores[name] = docs
            links[name] = edges
            required[name] = gold
    return {
        "stores": stores,
        "links": links,
        "probes": [[None, q, []] for q in questions],
    }, required


def worker():
    code = replay.worker().replace(
        '"current","guidance","current_reverse","guidance_reverse"',
        '"current","combined","current_plain","combined_plain"',
    )
    for before, after in [
        ('"stored (48)"', 'f"stored ({len(store)})"'),
        ("== len(ids) == 48", "== len(ids) == len(store)"),
        ('projects["links"]', 'projects["links"][arm]'),
        ("len(explicit) == 36", 'len(explicit) == len(projects["links"][arm])'),
        ("== 68", "== 8"),
    ]:
        assert before in code
        code = code.replace(before, after)
    return code


# Historical worker built from writer_guidance and lifecycle90 at cd1e0f6.
SCRIPT_SHA = "39fed81f70611c79fe7839bc66bea47e1d1c36fd6f961606436629b200232930"


def check(path):
    data = json.loads(path.read_text())
    r = data["receipt"]
    f, required = fixture()
    assert r["state"] == "passed" and r["cleaned"] and not r["error"]
    assert r["sha"] == "8e825a9df23701c5cfdf587676b86afe43723c6d"
    assert r["script_sha256"] == SCRIPT_SHA
    assert r["fixture_sha256"] == hashlib.sha256(json.dumps(f).encode()).hexdigest()
    arms = data["metrics"]
    assert (
        set(arms) == set(f["stores"])
        and len({a["query_digest"] for a in arms.values()}) == 1
    )
    for name, a in arms.items():
        assert (
            a["counts"] == {"matched": 8}
            and a["model"] == "BAAI/bge-small-en-v1.5"
            and a["size"] == 384
        )
        assert a["documents"] == len(f["stores"][name]) and a["edges"] == len(
            f["links"][name]
        )
        assert len(a["packets"]) == len(f["probes"])
    hits = {name: [] for name in arms}
    for i, (_, query, _) in enumerate(f["probes"]):

        def read(name, limit, i=i):
            return score.score(
                arms[name]["packets"][i], f["stores"][name], required[name][i], limit
            )

        budget = min(read(name, 100)[1] for name in arms)
        for name in arms:
            hits[name].append((read(name, budget)[0], read(name, 100)[0]))
        print(query[:42], budget, {name: values[-1] for name, values in hits.items()})
    return hits


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    audit()
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--generate", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        check(args.verify)
    else:
        script = worker().encode()
        if hashlib.sha256(script).hexdigest() != SCRIPT_SHA:
            parser.error("Restore writer_guidance and lifecycle90 from cd1e0f6")
        out = args.generate
        out.mkdir(exist_ok=True)
        if any(out.iterdir()):
            parser.error("Use an empty output directory")
        for name, blob in [("trial.py", script), ("trial.json", json.dumps(fixture()[0]).encode())]:
            with (out / name).open("xb") as file:
                file.write(blob)
