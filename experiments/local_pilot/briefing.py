"""Fixed BGE policy controls against the disposable db9150a AutoMem service.

Use run_briefing.sh. Only the decay pass has a simulated clock here. The
read path sees a static corpus in the past, with access updates disabled.
"""

import json
import os
import sys
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean

RATES = (0.01, 0.005, 0.02)
ARMS = {
    "current": (False, False),
    "expiry": (True, False),
    "split_only": (False, True),
    "split_expiry": (True, True),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sources():
    """All source briefings, independent of which records a query retrieves."""
    from replay import earlier, topics

    for day, weekday in enumerate(earlier):
        for i, (name, _, todo, detail, _, _) in enumerate(topics):
            text = f"Daily context briefing. {weekday} priorities for {name}. Today, {todo}."
            if day == 2:
                text += " Site notes confirm " + detail + "."
            yield i, day, name, text


def populate(add, call, ids, expire, split, generated=None):
    from live import link
    from replay import date, v

    extracted = []
    for i, day, name, text in sources():
        add(
            f"brief{i}-{day}",
            text,
            day + i / 24,
            v(text),
            kind=None,
            tags=["daily-context", f"project-{i}"],
            extra={"t_invalid": date(day + 1)} if expire else {},
        )
        if generated is not None and generated[digest(text)]:
            # Attach the original project title for context, never the answer key.
            note = f"{name}. {generated[digest(text)]}"
            extracted.append((i, day, note))
    add_outcomes(add, call, ids, split)
    for i, day, note in extracted:
        key = f"derived{i}-{day}"
        add(key, note, day + i / 24, v(note), imp=0.5, tags=["fact", f"project-{i}"])
        link(call, ids, [(key, f"brief{i}-{day}", "DERIVED_FROM")])


def add_outcomes(add, call, ids, split):
    from live import link
    from replay import topics, v

    if split:
        from split import notes

    for i, (_, answer, *_) in enumerate(topics):
        add(
            f"answer{i}",
            answer,
            6 + i / 24,
            v(answer),
            kind="Decision",
            tags=["decision", f"project-{i}"],
        )
        if split:
            add(
                f"fact{i}",
                notes[i],
                2 + i / 24,
                v(notes[i]),
                imp=0.5,
                tags=["fact", f"project-{i}"],
            )
            link(call, ids, [(f"fact{i}", f"brief{i}-2", "DERIVED_FROM")])


def populate_selective(add, call, ids, read, client, collection, plan):
    from live import link
    from replay import date, v
    from selective import schedule_linked

    expected, links = {}, []
    for i, day, project, text in sources():
        decision = plan[digest(text)]
        key = f"brief{i}-{day}"
        when = day + i / 24
        expiry = date(day + 1) if decision.transient else None
        source = add(
            key,
            text,
            when,
            v(text),
            kind=None,
            tags=["daily-context", f"project-{i}"],
            extra={"t_invalid": expiry} if expiry else {},
        )
        expected[source] = (text, date(when), expiry)
        if decision.span:
            require(decision.span in text, "missing original span")
            note = f"{project}. {decision.span}."
            derived = f"derived{i}-{day}"
            note_id = add(derived, note, when, v(note), imp=0.5, tags=["fact", f"project-{i}"])
            expected[note_id] = (note, date(when), None)
            link(call, ids, [(derived, key, "DERIVED_FROM")])
            links.append((note_id, source))
            schedule_linked(call, read, client, collection, expected, links, source, date(day + 1))
    # Finish every expiry decision and write before admitting later outcomes.
    add_outcomes(add, call, ids, False)
    return expected, links


def questions():
    from replay import topics

    for i, (*_, now, hist) in enumerate(topics):
        yield ("now", i, now, [f"answer{i}"], "current")
        yield ("unique_detail", i, hist, [f"brief{i}-2", f"fact{i}", f"derived{i}-2"], "current")
        yield ("history_source", i, hist, [f"brief{i}-2"], "history")


def probe(call, ids, weight, reverse=False):
    from replay import v, vstr

    decode = {v: k for k, v in ids.items()}
    ranked, scores, latency, packets = {}, {}, [], {}
    cases = list(questions())
    for kind, i, q, _, mode in reversed(cases) if reverse else cases:
        vector = vstr(v(q))
        start = time.perf_counter()
        response = call("/recall", query=q, embedding=vector, limit=5, state_mode=mode)
        latency.append((time.perf_counter() - start) * 1000)
        require(response["score_weights"]["relevance"] == weight, "weight drift")
        key = f"{kind}-{i}"
        rows = response["results"]
        ranked[key] = [decode[row["id"]] for row in rows]
        require(len(set(ranked[key])) == len(rows) <= 5, "duplicate or over limit")
        scores[key] = {decode[row["id"]]: round(row["final_score"], 6) for row in rows}
        # Only the fictional query and visible text go to the offline reader.
        packets[key] = {
            "question": q,
            "mode": mode,
            "quotes": [row["memory"]["content"] for row in rows],
        }
    metrics = {}
    for kind, i, _, gold, _ in cases:
        rows = ranked[f"{kind}-{i}"]
        rank = next((p for p, label in enumerate(rows, 1) if label in gold), None)
        m = metrics.setdefault(
            kind, {"hits_at_1": 0, "hits_at_5": 0, "slots": 0, "briefs": 0, "ranks": []}
        )
        m["ranks"].append(rank)
        m["hits_at_1"] += int(rank == 1)
        m["hits_at_5"] += int(rank is not None)
        m["slots"] += len(rows)
        m["briefs"] += sum(label.startswith("brief") for label in rows)
    return {
        "metrics": metrics,
        "ranked": ranked,
        "scores": scores,
        "latency": latency,
        "packets": packets,
    }


def fingerprint(read, client, name, ids):
    graph = sorted(read("MATCH (m:Memory) RETURN m.id, properties(m)"))
    edges = sorted(
        read("MATCH (m:Memory)-[r]->(n:Memory) RETURN m.id, n.id, type(r), properties(r)")
    )
    points = client.retrieve(name, list(ids.values()), with_vectors=True, with_payload=True)
    require(
        set(ids.values()) == {p.id for p in points} == {row[0] for row in graph},
        "different graph/vector IDs",
    )
    return digest([graph, edges, sorted((p.id, p.vector, p.payload) for p in points)])


def apply_rate(read, graph, client, name, ids, day, rate):
    from automem.config import CONSOLIDATION_DECAY_IMPORTANCE_THRESHOLD as threshold
    from consolidation import ConsolidationScheduler, MemoryConsolidator
    from replay import date

    require(threshold == 0.3, "unexpected scheduler threshold")
    # Start each pass with identical scores. Reads cannot reinforce access.
    read("MATCH (m:Memory) SET m.relevance_score = 0.5, m.last_accessed = m.timestamp")
    client.set_payload(name, {"relevance_score": 0.5}, points=list(ids.values()), wait=True)
    scorer = MemoryConsolidator(graph, client, collection_name=name, base_decay_rate=rate)
    scorer.set_evaluation_clock(datetime.fromisoformat(date(day)))
    scheduler = ConsolidationScheduler(scorer)
    start = time.perf_counter()
    (result,) = scheduler.run_scheduled_tasks(force="decay", decay_threshold=threshold)
    elapsed = time.perf_counter() - start
    require(
        result["success"] and result["steps"]["decay"]["processed"] == len(ids),
        "decay pass incomplete",
    )
    stored = dict(read("MATCH (m:Memory) RETURN m.id, m.relevance_score"))
    points = client.retrieve(name, list(ids.values()), with_payload=["relevance_score"])
    require(set(stored) == {p.id for p in points} == set(ids.values()), "missing vectors")
    require(
        all(abs(p.payload["relevance_score"] - stored[p.id]) < 1e-6 for p in points),
        "vector relevance differs from graph",
    )
    return {k: stored[mid] for k, mid in ids.items()}, elapsed


def delta(a, b):
    return {
        "changed_rankings": sum(a["ranked"][k] != v for k, v in b["ranked"].items()),
        "changed_scores": sum(a["scores"][k] != v for k, v in b["scores"].items()),
        "changed_text": sum(a["packets"][k] != v for k, v in b["packets"].items()),
    }


def experiment(arm, weight=0.0, replica=False, rates=False, generated=None, plan=None):
    from audit import FalkorDB, QdrantClient, date, lab, mature
    from live import percentile

    started = time.perf_counter()
    with lab("enriched", weight) as (call, read, ids, add, _):
        name = call("/health")["graph"]
        require(name.startswith("lab_"), "unexpected graph")
        graph = FalkorDB(host="127.0.0.1", port=16387).select_graph(name)
        client = QdrantClient(url="http://127.0.0.1:16338", timeout=15)
        if plan is not None:
            from selective import verify

            expected, links = populate_selective(add, call, ids, read, client, name, plan)
        else:
            options = ARMS[arm] if generated is None else (True, False)
            populate(add, call, ids, *options, generated=generated)
        mature(call, "enriched", date(7))
        if plan is not None:
            verify(read, client, name, expected, links)
        prep_s = time.perf_counter() - started
        rows = []
        first = None
        for day in [30, 365] if rates else [30]:
            reference = None
            for rate in RATES if rates else RATES[:1]:
                stored, elapsed = apply_rate(read, graph, client, name, ids, day, rate)
                before = fingerprint(read, client, name, ids)
                run = probe(call, ids, weight, replica)
                if plan is not None:
                    reverse = probe(call, ids, weight, not replica)
                    require(not any(delta(run, reverse).values()), "selective probe drift")
                if first is None:
                    first = run
                if reference is None:
                    reference = (stored, run)
                changed = sum(abs(v - reference[0][k]) > 1e-6 for k, v in stored.items())
                observed = delta(reference[1], run)
                if rates and rate != 0.01 and day == 30:
                    require(changed, "rate did not reach stored scores")
                    if weight:
                        require(observed["changed_scores"], "no positive control signal")
                    else:
                        require(not any(observed.values()), "unexpected rate effect at weight zero")
                times = []
                if not rates and arm == "current":
                    for direction in (not replica, replica, not replica, replica):
                        repeat = probe(call, ids, weight, direction)
                        require(not any(delta(run, repeat).values()), "within-arm drift")
                        times.extend(repeat["latency"])
                require(before == fingerprint(read, client, name, ids), "probe changed stores")
                rows.append(
                    dict(
                        day=day,
                        rate=rate,
                        weight=weight,
                        scored=len(stored),
                        mean_relevance=round(mean(stored.values()), 6),
                        changed_relevance=changed,
                        **observed,
                        eligible_for_association=sum(v > 0.3 for v in stored.values()),
                        metrics=run["metrics"],
                        decay_s=round(elapsed, 4),
                    )
                )
        client.close()
        timing = {f"p{p}_ms": percentile(times, p / 100) for p in (50, 95)} if times else {}
        return dict(arm=arm, rows=rows, prep_s=round(prep_s, 3), warm_n=len(times), **timing), first


def run_selective(revision):
    from replay import earlier, topics
    from selective import POLICIES, DayTask, decide

    frozen = json.loads(Path("reader-cache/notes.json").read_text())
    reference = json.loads(Path("briefing-result.json").read_text())
    require(reference["bge_revision"] == revision, "embedding revision drift")
    inventory = {digest(text) for *_, text in sources()}
    require(len(inventory) == 25 and inventory == set(frozen["notes"]), "source revision drift")
    plans = {}
    for arm in POLICIES:
        plans[arm] = {
            digest(text): decide(
                arm,
                text,
                DayTask(earlier[day], project, topics[i][2]),
                frozen["notes"][digest(text)],
            )
            for i, day, project, text in sources()
        }
    decisions = {
        arm: {key: asdict(value) for key, value in plan.items()} for arm, plan in plans.items()
    }
    decision_path = Path("selective-decisions.json")
    if decision_path.exists():
        require(json.loads(decision_path.read_text()) == decisions, "frozen decisions changed")
    else:
        decision_path.write_text(json.dumps(decisions, sort_keys=True))
    rows, packets = [], {}
    for arm, plan in plans.items():
        result, run = experiment(arm, plan=plan)
        result["decisions"] = dict(Counter(d.reason for d in plan.values()))
        rows.append(result)
        packets[arm] = run["packets"]
    report = {
        "version": 1,
        "bge_revision": revision,
        "arms": rows,
        "extraction_digest": digest(frozen),
        "decisions_digest": digest(decisions),
        "packets_digest": digest(packets),
    }
    packet_path = Path("selective-reader-inputs.json")
    report_path = Path("selective-briefing-result.json")
    if report_path.exists():
        previous = json.loads(report_path.read_text())
        require(json.loads(packet_path.read_text()) == packets, "repeat packet drift")
        for key in ("bge_revision", "extraction_digest", "decisions_digest", "packets_digest"):
            require(previous[key] == report[key], "repeat input drift")
        for old, new in zip(previous["arms"], rows, strict=True):
            require(
                old["arm"] == new["arm"] and old["rows"][0]["metrics"] == new["rows"][0]["metrics"],
                "repeat retrieval drift",
            )
    else:
        packet_path.write_text(json.dumps(packets))
        report_path.write_text(json.dumps(report, indent=2) + "\n")
    print("Verified selective expiry, linked notes, opposite-order probes and unchanged evidence.")


def main():
    root = Path(os.environ["LAB_ROOT"]).resolve()
    require(
        root == Path.cwd() / "base" and (root.parent / "revisions.txt").is_file(),
        "run in the disposable lab",
    )
    sys.path.insert(0, str(root.parent / "checks"))
    from replay import v
    from stack import REVISION

    require(len(v("dimension check")) == 384, "unexpected model dimensions")
    if sys.argv[1:] == ["--selective"]:
        run_selective(REVISION)
        return
    if sys.argv[1:] == ["--audit"]:
        from expiry_audit import compare

        audit = compare()
        Path("expiry-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
        print("Verified summary audit.")
        return
    started = time.perf_counter()
    if sys.argv[1:] == ["--generated"]:
        frozen = json.loads(Path("reader-cache/notes.json").read_text())
        data, run = experiment("generated_expiry", generated=frozen["notes"])
        Path("generated-reader-inputs.json").write_text(json.dumps({data["arm"]: run["packets"]}))
        Path("generated-briefing-result.json").write_text(json.dumps(data, indent=2) + "\n")
        print("Verified generated arm.")
        return
    require(not sys.argv[1:], "unexpected options")
    Path("briefing-sources.json").write_text(json.dumps(sorted(text for *_, text in sources())))
    current, first = experiment("current")
    replica, second = experiment("current", replica=True)
    aa = delta(first, second)
    print("A/A", aa, flush=True)
    require(not any(aa.values()), "baseline drift across isolated replicas")
    arms = [current]
    packets = {"current": first["packets"]}
    for arm in list(ARMS)[1:]:
        data, run = experiment(arm)
        arms.append(data)
        packets[arm] = run["packets"]
    previous = json.loads(Path("results/retention.json").read_text())
    for run in arms:
        require(run["rows"][0]["metrics"] == previous[run["arm"]], "retention parity failed")
    rates = [experiment("current", weight=w, rates=True)[0] for w in (0, 0.2)]
    report = {
        "version": 1,
        "bge_revision": REVISION,
        "aa": aa,
        "replica": replica,
        "arms": arms,
        "rates": rates,
        "elapsed_s": round(time.perf_counter() - started, 3),
    }
    Path("reader-inputs.json").write_text(json.dumps(packets))
    Path("briefing-result.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Verified retention, paired rate controls and read-only probes.")


if __name__ == "__main__":
    main()
