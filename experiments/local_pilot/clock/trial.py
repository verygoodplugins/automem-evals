"""Public fixtures and aggregate-only trial output for the historical clock."""

import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta, timezone
from time import perf_counter

from .engine import Clock, Event, digest
from .model import DAY, Settings

START = datetime(2025, 1, 1, 23, 59, 30, tzinfo=UTC)


def at(seconds):
    return (START + timedelta(seconds=seconds)).isoformat()


def scenario(days, memories):
    """Deterministic, growing synthetic corpus. All access events are scripted."""
    if days < 2 or memories < 2:
        raise ValueError("use at least two days and two source memories")
    events = []

    def emit(second, kind, timestamp=None, **payload):
        events.append(Event(at(second), len(events), kind, payload, timestamp))

    def add_parcel(i):
        mid = f"note-{i}"
        topic = f"Orchard{i // 10:04d}"
        content = f"{topic} parcel {i}. Daily briefing. The permit reference is"
        reference = f"O-{i:05d}"
        query = f"{topic} parcel {i} permit reference?"
        second = (0, 45)[i] if i < 2 else 120 + (i - 2) * ((days - 1) * DAY - 240) // (memories - 1)
        expires = i % 25 == 1
        midnight = ((second - 30) // DAY + 1) * DAY + 30
        original = None
        if i == 1:
            # First arrival after midnight, dated two hours earlier in another offset.
            original = (
                (START - timedelta(hours=2)).astimezone(timezone(timedelta(hours=-5))).isoformat()
            )
        edited = i % 100 == 0
        value = f"DRAFT-{i}" if edited else reference
        emit(
            second,
            "create",
            timestamp=original,
            id=mid,
            content=f"{content} {value}.",
            t_invalid=at(midnight) if expires else None,
            type="Decision" if i % 6 == 0 else "Context",
            importance=(0.6, 0.3, 0.29, 0.8, 0.5)[i % 5],
        )

        def probe(offset, *, expected=True, fact=reference, history=False, **filters):
            labels = {
                "expected_ids": [mid] if expected else [],
                "forbidden_ids": [] if expected else [mid],
                "required_facts": [fact] if expected else [],
            }
            emit(
                second + offset,
                "probe",
                query=query,
                limit=5,
                labels=labels,
                state_mode="history" if history else "current",
                **filters,
            )

        if edited:
            emit(second + 31, "edit", id=mid, content=f"{content} {reference}.")
            probe(DAY)
        if i == 0:
            probe(10, time_query="today", fact=value)
            probe(35, time_query="yesterday")
        if i == 1:
            probe(-1, time_query="yesterday", expected=False)
            probe(1, time_query="yesterday")
            probe(DAY, expected=False)
        if i % 100 == 1:
            probe(DAY, history=True)
        if i % 50 == 0:
            emit(second + 90, "access", id=mid)
        if i % 10 == 1:
            emit(second + 1, "link", source=mid, target=f"note-{i - 1}", relation="RELATES_TO")
        if i % 100 == 30:
            emit(second + 500, "invalidate", id=mid)
        if i % 500 == 99:
            emit(second + 600, "delete", id=mid)

    for i in range(memories):
        add_parcel(i)
    return events


def _receipt(request):
    """Parity-only deterministic stub. No inference."""
    ref = digest(request)
    return {
        "job_id": f"job-{request['sequence']}",
        "status": "complete",
        "request_digest": ref,
        "result_ref": "synthetic:" + ref,
    }


def verify_parity():
    """Compare every simulated poll against event jumps and a JSON round trip."""
    events = scenario(30, 500)
    settings = Settings()
    end = at(30 * DAY + settings.tick)  # exercise first cluster after bootstrap
    uninterrupted = Clock(at(0), events, worker=_receipt)
    stepped = Clock(at(0), events, worker=_receipt)
    interrupted = Clock(at(0), events, worker=_receipt)
    stepped.advance(end, stepped=True)
    uninterrupted.advance(end)
    interrupted.advance(at(15 * DAY + 13))
    saved = json.loads(json.dumps(interrupted.checkpoint()))
    resumed = Clock.resume(saved, worker=_receipt)
    resumed.advance(end)
    fingerprint = uninterrupted.checkpoint()["checksum"]
    for engine in (stepped, resumed):
        if engine.checkpoint()["checksum"] != fingerprint:
            raise RuntimeError("scheduler, evidence or restart state diverged")
    if uninterrupted.jobs != {"decay": 30, "creative": 4, "cluster": 1, "forget": 0, "identity": 0}:
        raise RuntimeError("unexpected scheduler counts")
    if not uninterrupted.affected["summaries"] or not uninterrupted.affected["discovered"]:
        raise RuntimeError("missing maintenance positive control")
    return dict(
        days=30,
        bootstrap_s=settings.tick,
        stepped_polls=stepped.polls,
        jump_polls=uninterrupted.polls,
        restart_at=saved["state"]["now"],
        jobs=dict(uninterrupted.jobs),
        affected=dict(uninterrupted.affected),
        events=len(events),
        probes=len(uninterrupted.evidence),
        receipts=len(uninterrupted.receipts),
        fingerprint=fingerprint,
        **uninterrupted.snapshots(),
    )


def run_trial(
    *,
    days=30,
    memories=500,
    rate=0.01,
    weight=0.0,
    seed=42,
    worker=None,
    on_probe=None,
    after_job=None,
):
    """Return only aggregates. Run verify_parity() before a longer sweep."""
    start = perf_counter()
    events = scenario(days, memories)
    settings = Settings(rate=rate, weight=weight, enrichment=worker is not None)
    engine = Clock(
        at(0),
        events,
        settings=settings,
        seed=seed,
        worker=worker,
        on_probe=on_probe,
        after_job=after_job,
    )
    engine.timings["prepare"] = perf_counter() - start
    engine.advance(at(days * DAY))
    if engine.cursor != len(events):
        raise RuntimeError("unapplied fixture events")
    for mid, vector in engine.vectors.items():
        if vector["relevance_score"] != engine.graph[mid].relevance_score:
            raise RuntimeError("graph and vector relevance diverged")
    scores = [
        m.relevance_score
        for m in engine.graph.values()
        if m.relevance_score is not None and m.id in engine.vectors
    ]
    evidence_ids = [[hit["id"] for hit in p["hits"]] for p in engine.evidence]
    checks = {
        "answerable": 0,
        "required_id_found": 0,
        "required_text_found": 0,
        "unanswerable": 0,
        "forbidden_id_found": 0,
    }
    for result, ids in zip(engine.evidence, evidence_ids):
        labels = events[result["sequence"]].payload["labels"]
        if labels["expected_ids"]:
            checks["answerable"] += 1
            checks["required_id_found"] += set(labels["expected_ids"]) <= set(ids)
            checks["required_text_found"] += all(
                any(fact in hit["content"] for hit in result["hits"])
                for fact in labels["required_facts"]
            )
        else:
            checks["unanswerable"] += 1
            checks["forbidden_id_found"] += bool(set(labels["forbidden_ids"]) & set(ids))
    report = dict(
        backend="in_memory_one_hot_v1",
        days=days,
        memories=memories,
        rate=rate,
        weight=weight,
        seed=seed,
        settings=asdict(settings),
        start=at(0),
        end=engine.now.isoformat(),
        event_counts=dict(engine.event_counts),
        jobs=dict(engine.jobs),
        affected=dict(engine.affected),
        polls=engine.polls,
        ticks=engine.ticks,
        receipts=len(engine.receipts),
        pending_events=0,
        graph_nodes=len(engine.graph),
        vectors=len(engine.vectors),
        edges=len(engine.edges),
        scored_sources=len(scores),
        mean_relevance=sum(scores) / len(scores) if scores else None,
        evidence_checks=checks,
        rank_digest=digest(evidence_ids),
        timings_s=dict(engine.timings),
        **engine.snapshots(),
    )
    report["wall_s"] = perf_counter() - start
    return report
