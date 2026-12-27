"""Mechanism probes for the AutoMem controlled lab. No production client or data."""

from pathlib import Path
from datetime import datetime, timedelta, timezone
import sys, json, os
from falkordb import FalkorDB
from qdrant_client import QdrantClient
from contextlib import contextmanager

here = Path(__file__).resolve().parent
root = Path(os.environ.get("LAB_ROOT", here.parent / "base")).resolve()
cache = Path(os.environ.get("LAB_MODELS", "/tmp/lab-models"))
sys.path[:0] = [
    str(root / "automem-evals/experiments/controlled"),
    str(root / "automem"),
]
import dotenv

dotenv.load_dotenv = lambda *a, **k: False
from stack import stack, mature
from live import link
from consolidation import MemoryConsolidator

start = datetime(2025, 9, 24, 12, tzinfo=timezone.utc)


def date(d):
    return (start + timedelta(days=d)).isoformat()


def vec(i):
    return [float(i == j) for j in range(384)]


def vstr(v):
    return ",".join(map(str, v))


def dump(name, d):
    (here / (name + ".json")).write_text(json.dumps(d, indent=2))
    if not name.startswith("raw"):
        print(name, json.dumps(d))


@contextmanager
def lab(profile="cold", weight=0):
    with stack(profile, cache, weight) as call:
        name = call("/health")["graph"]
        assert name.startswith("lab_")
        graph = FalkorDB(host="127.0.0.1", port=16387).select_graph(name)

        def read(q, **args):
            return graph.query(q, args).result_set

        ids = {}

        def add(key, text, day=0, x=0, kind="Context", imp=0.7, tags=None, extra=None):
            data = dict(
                content=text,
                timestamp=date(day),
                t_valid=date(day),
                embedding=vec(x) if type(x) == int else x,
                importance=imp,
                tags=tags or ["lab-fixture"],
            )
            if kind:
                data["type"] = kind
            data.update(extra or {})
            res = call("/memory", data)
            assert res["qdrant"] == "stored"
            ids[key] = res["memory_id"]
            return ids[key]

        def step(mode, d):
            r = call(
                "/consolidate", dict(mode=mode, dry_run=False, reference_time=date(d))
            )["consolidation"]
            assert r["success"] and r["reference_time"] == date(d)
            return r["steps"][mode]

        try:
            yield call, read, ids, add, step
        finally:
            graph.delete()


def decay(w=0):
    with lab(weight=w) as (call, read, ids, add, step):
        add("insight", "The first demo of the observatory worked.", 0, 0, "Insight", 1)
        add(
            "brief", "Daily context briefing about the observatory.", 0, 1, "Habit", 0.7
        )
        add("plain", "Observer requests a replacement badge.", 0, 2, "Context", 0.5)

        def scores():
            rr = call("/recall", query="observatory", embedding=vstr(vec(0)), limit=5)
            assert rr["score_weights"]["relevance"] == w
            return {
                k: round(row["final_score"], 6)
                for row in rr["results"]
                for k, mid in ids.items()
                if row["id"] == mid
            }

        # Simulate the last access coinciding with the event. The API clock patch
        # only changes lifecycle jobs. Use paired recall calls at fixed event age.
        read("MATCH (m:Memory) SET m.last_accessed = m.timestamp")
        out = {"before": scores(), "checkpoints": {}}
        for d in [1, 7, 30, 90, 180, 365, 540]:
            step("decay", d)
            vals = {
                k: round(rel, 6)
                for mid, rel in read("MATCH (m:Memory) RETURN m.id,m.relevance_score")
                for k, v in ids.items()
                if v == mid
            }
            out["checkpoints"][d] = vals
            if d in (1, 540):
                out["scores_day_" + str(d)] = scores()
        f = step("forget", 540)
        out["default_forget"] = {
            k: len(v) if type(v) == list else v for k, v in f.items()
        }
        out["importance_after"] = {
            k: imp
            for mid, imp in read("MATCH (m:Memory) RETURN m.id,m.importance")
            for k, v in ids.items()
            if v == mid
        }
        graph = FalkorDB(host="127.0.0.1", port=16387).select_graph(
            call("/health")["graph"]
        )
        sim = MemoryConsolidator(graph, delete_threshold=0, archive_threshold=0.31)
        sim.set_evaluation_clock(datetime.fromisoformat(date(540)))
        f = sim.apply_controlled_forgetting(dry_run=True)
        out["dry_run_archive_031"] = {
            k: [
                label
                for label, mid in ids.items()
                if any(item["id"] == mid for item in f[k])
            ]
            for k in ("archived", "protected", "deleted")
        }
        dump("decay_" + str(w), out)


def dream():
    with lab() as (call, read, ids, add, step):
        add("train", "I decided to take the train to Rome.", 0, 0, "Decision")
        add("pi", "I decided to use Python for my telescope.", 1, 1, "Decision")
        add("keys", "The spare keys are under a flowerpot.", 2, 2)
        add("show", "The jazz concert starts at noon.", 3, 3)
        step("decay", 4)
        counts = step("creative", 4)
        inverse = {v: k for k, v in ids.items()}
        edges = sorted(
            [inverse[a], inverse[b], rel, kind, sim]
            for a, b, rel, kind, sim in read(
                "MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r),r.kind,r.similarity"
            )
        )
        dump(
            "dream",
            dict(
                created=counts["created"],
                edges=edges,
                second=step("creative", 4)["created"],
            ),
        )


def cluster():
    with lab() as (call, read, ids, add, step):
        for i, n in enumerate(
            [
                "Calibrated optics",
                "Assembled tripod",
                "Filed permit",
                "Finished mount",
                "First light",
            ]
        ):
            add(str(i), "Orion project. " + n + ".", i * 3, 0)
        step("decay", 13)
        output = []
        for i in range(3):
            info = step("cluster", 13) if i else None
            rr = call(
                "/recall", query="Orion project", embedding=vstr(vec(0)), limit=10
            )
            output.append(
                dict(
                    runs=i,
                    returned_originals=sum(
                        row["id"] in ids.values() for row in rr["results"]
                    ),
                    returned_all=len(rr["results"]),
                    meta=read("MATCH (m:MetaMemory) RETURN count(m)")[0][0],
                    summarizes=read(
                        "MATCH (:MetaMemory)-[r:SUMMARIZES]->(:Memory) RETURN count(r)"
                    )[0][0],
                    span=info["sample_clusters"][0]["time_span_days"] if info else None,
                )
            )
        dump("cluster", output)


def diamond():
    with lab() as (call, read, ids, add, step):
        add("a", "Comet launch succeeded at dawn.", 0, 0, tags=["seed"])
        add("b", "Comet tracking began at noon.", 0, 0, tags=["seed"])
        add("c", "Insure the vehicle before departure.", 1, 1, tags=["other"])
        link(call, ids, [("a", "c", "LEADS_TO"), ("b", "c", "RELATES_TO")])
        r = call(
            "/recall",
            query="Comet",
            tags="seed",
            embedding=vstr(vec(0)),
            expand_relations="true",
            limit=5,
        )
        dump("raw_diamond", r)
        c = [item for item in r["results"] if item["id"] == ids["c"]]
        dump(
            "diamond",
            dict(
                total=len(r["results"]),
                unique=len(set(row["id"] for row in r["results"])),
                shared_returned=len(c),
                paths=len(c[0].get("relations", [])) if c else None,
                same_array=bool(
                    c
                    and c[0].get("relations")
                    and c[0].get("relations") == c[0].get("related_to")
                ),
            ),
        )


def enriched():
    with lab("enriched") as (call, read, ids, add, step):
        # Anchor within the real temporal linker's wall-clock cutoff.
        d = (datetime.now(timezone.utc) - start).days - 2
        for i, trailer in enumerate(
            [
                "Coffee at noon.",
                "Visit the school.",
                "Water the herbs.",
                "Sort photos.",
                "Take recycling out.",
                "Meet a friend.",
            ]
        ):
            add(
                str(i),
                "Daily context briefing. " + trailer,
                d + i / 24,
                i,
                kind=None,
                imp=0.7,
                tags=["daily-context"],
            )
        for j, trailer in enumerate(
            ["I prefer bikes.", "We often cook.", "We decided to use Rust."]
        ):
            add(
                "plus" + str(j),
                "Daily context briefing. " + trailer,
                d + (6 + j) / 24,
                6 + j,
                kind=None,
                tags=["daily-context"],
            )
        long = (
            "Daily context briefing. "
            + "Check the temperature in the observatory. " * 300
        )[:8280].rstrip()
        long = long.ljust(8280, "x")
        tags = ["daily-context", "long-fixture"] + [
            f"entity:projects:sample-{j:02d}" for j in range(46)
        ]
        add(
            "old",
            long,
            d + 9 / 24,
            9,
            kind=None,
            tags=tags,
            extra={"metadata": {"activity": "weather", "origin": "fixture"}},
        )
        profile = mature(call, "enriched", date(d + 1))
        r = call(
            "/recall",
            query="daily context briefing",
            tags="long-fixture",
            embedding=vstr(vec(9)),
            limit=5,
        )
        dump("raw_long", r)
        dump("raw_fetch", call("/memory/" + ids["old"]))
        info = read("MATCH (m:Memory) RETURN m.id, m.type, m.summary")
        rels = read("MATCH (m:Memory)-[r]->(b) RETURN type(r),count(r)")
        old = r["results"][0]["memory"]
        dump(
            "enrichment",
            dict(
                workers=profile,
                types={k: t for k, v in ids.items() for mid, t, _ in info if mid == v},
                summary_prefix=sum(
                    1 for mid, t, s in info if s == "Daily context briefing."
                ),
                edges=rels,
                long_chars=len(old["content"]),
                tags=len(old["tags"]),
                summary_len=len(old.get("summary", "")),
                raw_item_fields=sorted(r["results"][0]),
                raw_memory_fields=sorted(old),
            ),
        )


if __name__ == "__main__":
    for test in (dream, cluster, diamond, decay, lambda: decay(0.2), enriched):
        test()
