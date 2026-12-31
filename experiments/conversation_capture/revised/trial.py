"""Build the public replay and check a watched receipt. No model credentials."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "writer_guidance"))
import replay
import score

REV = "b6cdc476c6315af2d43ceaf74514357139597e77"
GROUPS = {"current1": "ad", "revised1": "bc", "current2": "fg", "revised2": "eh"}
QUESTIONS = ("handoff", "page", "fix", "preference", "primary", "secondary")


def worker():
    # Keep the previous study's fixed clock, embedding instrumentation and packing.
    code = replay.worker()
    for before, after in [
        ("8e825a9df23701c5cfdf587676b86afe43723c6d", REV),
        ('VECTOR_SIZE="384",', 'VECTOR_SIZE="384", JIT_ENRICHMENT_ENABLED="false",'),
        ('"stored (48)"', 'f"stored ({len(store)})"'),
        ("== len(ids) == 48", "== len(ids) == len(store)"),
        (
            'for a, b, t in projects["links"]:',
            'for a, b, t, strength in projects["links"][arm]:',
        ),
        ('"strength":0.95', '"strength":strength'),
        (
            "len(explicit) == 36",
            'len(explicit) == len(projects["links"][arm]) == len(actual)',
        ),
        ("== 68", "== 12"),
        (
            '("current","guidance","current_reverse","guidance_reverse")',
            '("current1","revised1","minus1","current2","revised2","minus2")',
        ),
    ]:
        assert before in code
        code = code.replace(before, after)
    return code


def fixture():
    histories = json.loads((HERE / "traces.json").read_text())
    stores, links, gold = {}, {}, {}
    questions = []
    for arm, lanes in GROUPS.items():
        docs, edges, targets, queries = {}, [], [], []
        for lane in lanes:
            history = histories[lane]
            project = history["project"]
            active = {k: v for k, v in history["memories"].items() if not v["retired"]}
            names = {}
            for key, mem in active.items():
                # Keep the same IDs for a fix or preference regardless of creation order.
                role = key if key in ("m2", "m3", "m4", "m5") else mem["type"]
                name = project + role
                assert name not in docs
                names[key] = name
                docs[name] = {
                    f: mem[f] for f in ("content", "type", "tags", "importance")
                }
            edges.extend(
                [names[a], names[b], kind, w]
                for a, b, kind, w in history["edges"]
                if a in active and b in active
            )
            d, c, f, p = (
                project + suffix
                for suffix in ("Decision", "m3", "Insight", "Preference")
            )
            queries.extend(history["questions"])
            targets.extend([[d, c, f, p], [d, c], [f], [p], [c], [project + "m4"]])
        assert all(set(row) <= docs.keys() for row in targets)
        assert len({doc["content"] for doc in docs.values()}) == len(docs)
        assert not questions or questions == queries
        questions = queries
        stores[arm], links[arm], gold[arm] = docs, sorted(edges), targets
        if arm.startswith("revised"):
            minus = "minus" + arm[-1]
            stores[minus], gold[minus] = docs, targets
            links[minus] = [
                edge
                for edge in links[arm]
                if not (edge[0].endswith("Decision") and edge[1].endswith(("m3", "m4")))
            ]
    return {
        "stores": stores,
        "links": links,
        "probes": [
            [kind, q, []] for kind, q in zip(QUESTIONS * 2, questions, strict=True)
        ],
    }, gold


# Generated using writer_guidance and lifecycle90 from cd1e0f6.
SCRIPT_SHA = "0d382e3116a6a34e03411f8e137fb33f3482676b3c1132b7d9307a648f38f81f"


def inputs():
    script = worker().encode()
    if hashlib.sha256(script).hexdigest() != SCRIPT_SHA:
        raise ValueError("Restore writer_guidance and lifecycle90 from cd1e0f6")
    return script, json.dumps(fixture()[0]).encode()


def verify(path):
    data = json.loads(path.read_text())
    r, arms = data["receipt"], data["metrics"]
    assert (
        r["state"] == "passed" and r["cleaned"] and not r["error"] and r["sha"] == REV
    )
    f, _ = fixture()
    assert r["script_sha256"] == SCRIPT_SHA
    assert r["fixture_sha256"] == hashlib.sha256(json.dumps(f).encode()).hexdigest()
    assert set(arms) == set(f["stores"])
    assert len({a["query_digest"] for a in arms.values()}) == 1
    for name, a in arms.items():
        assert a["counts"] == {"matched": 12} and len(a["packets"]) == 12
        assert a["model"] == "BAAI/bge-small-en-v1.5" and a["size"] == 384
        assert a["documents"] == len(f["stores"][name]) and a["edges"] == len(
            f["links"][name]
        )
    return arms


def compare(arms):
    f, gold = fixture()
    for pair in "12":
        names = [prefix + pair for prefix in ("current", "revised", "minus")]
        for i, (category, question, _) in enumerate(f["probes"]):

            def hit(name, limit):
                return score.score(
                    arms[name]["packets"][i], f["stores"][name], gold[name][i], limit
                )

            # A diagnostic arm cannot shrink the primary test's allowance.
            budget = min(hit(n, 100)[1] for n in names[:2])
            # Sensitivity check after the run. Even unused space in the control
            # packet cannot be spent by the revised or diagnostic version.
            spent = hit(names[0], budget)[1]
            yield (
                pair,
                question,
                category,
                budget,
                *(tuple(hit(n, limit)[0] for n in names) for limit in [budget, 100]),
                tuple(hit(n, 100)[2] for n in names),
                (spent, *(hit(n, spent)[1] for n in names[1:])),
                (hit(names[0], budget)[0], *(hit(n, spent)[0] for n in names[1:])),
            )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", nargs=2, type=Path)
    mode.add_argument("--generate", type=Path)
    args = parser.parse_args()
    if args.verify:
        first, second = args.verify
        metrics = verify(first)
        assert metrics == verify(second)
        ids = {json.loads(path.read_text())["receipt"]["id"] for path in args.verify}
        if len(ids) != 2:
            parser.error("Provide receipts from two distinct runs")
        for row in compare(metrics):
            print(*row)
    else:
        path = args.generate
        path.mkdir(exist_ok=True)
        if any(path.iterdir()):
            parser.error("Use an empty output directory")
        for name, blob in zip(("trial.py", "trial.json"), inputs(), strict=True):
            with (path / name).open("xb") as file:
                file.write(blob)
