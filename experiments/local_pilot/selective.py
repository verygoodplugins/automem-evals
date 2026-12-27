"""Conservative source-only expiry decisions for the structured briefing fixture."""

import re
from dataclasses import dataclass
from datetime import datetime

POLICIES = ("transient_only", "selective_expiry")
WEEKDAY = re.compile(r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)")
TASK = re.compile(r"(?:ask for|check|compare|inspect|review|survey|tour|verify) [a-z]+(?: [a-z]+)?")
DETAIL = re.compile(
    r" Site notes confirm (?P<span>the (?P<role>[a-z]+) was (?P<name>[A-Z][a-z]+))\."
)


@dataclass(frozen=True)
class DayTask:
    """Trusted transient field from the writer, never inferred from the prose."""

    weekday: str
    project: str
    action: str

    def header(self):
        return (
            f"Daily context briefing. {self.weekday} priorities for {self.project}. "
            f"Today, {self.action}."
        )


@dataclass(frozen=True)
class Decision:
    reason: str
    span: str | None = None

    @property
    def transient(self):
        return self.reason == "transient"


def decide(policy, text, task, extraction):
    """Match the entire source, preserving every unsupported or ambiguous clause."""
    if policy not in POLICIES:
        raise ValueError("unrecognized policy")
    if (
        not isinstance(task, DayTask)
        or not all(isinstance(s, str) for s in (text, task.weekday, task.project, task.action))
        or not WEEKDAY.fullmatch(task.weekday)
        or not re.fullmatch(r"[A-Za-z][A-Za-z '-]{0,80}", task.project)
        or not TASK.fullmatch(task.action)
        or not text.startswith(task.header())
    ):
        return Decision("unknown_format")
    tail = text[len(task.header()) :]
    if not tail:
        return Decision("transient" if extraction is None else "conflicting_extraction")
    if policy == "transient_only":
        return Decision("substantive")
    match = DETAIL.fullmatch(tail)
    if not match:
        return Decision("unknown_format")
    if extraction is None:
        return Decision("abstained")
    # Require the same role, individual and past tense. Only the two copular
    # word orders are supported. Store the complete original clause in either case.
    inverse = f"{match['name']} was the {match['role']}"
    if (
        not isinstance(extraction, str)
        or not extraction.isascii()
        or extraction.removesuffix(".").casefold()
        not in {
            match["span"].casefold(),
            inverse.casefold(),
        }
    ):
        return Decision("unsupported")
    return Decision("linked", match["span"])


def verify(read, client, collection, expected, links):
    """Fail closed on missing source, wrong direction, edits or vector drift."""
    graph = {
        mid: (body, valid, invalid)
        for mid, body, valid, invalid in read(
            "MATCH (m:Memory) RETURN m.id, m.content, m.t_valid, m.t_invalid"
        )
    }
    edges = read("MATCH (n:Memory)-[:DERIVED_FROM]->(s:Memory) RETURN n.id, s.id")
    if sorted(map(tuple, edges)) != sorted(links):
        raise RuntimeError("derived source links differ")
    vectors = client.retrieve(collection, list(expected), with_payload=True, with_vectors=True)
    by_id = {p.id: p for p in vectors}
    for key, (content, valid, invalid) in expected.items():
        point = by_id.get(key)
        if not point or not point.vector or len(point.vector) != 384 or key not in graph:
            raise RuntimeError("unverified source or note")
        payload = point.payload
        for stored, start, end in (
            graph[key],
            (payload.get("content"), payload.get("t_valid"), payload.get("t_invalid")),
        ):
            if (
                stored != content
                or datetime.fromisoformat(start) != datetime.fromisoformat(valid)
                or (datetime.fromisoformat(end) if end else None)
                != (datetime.fromisoformat(invalid) if invalid else None)
            ):
                raise RuntimeError("source content or validity drift")


def schedule_linked(call, read, client, collection, expected, links, source_id, invalid):
    """Only mark a source after its replacement and edge pass readback."""
    replacements = [note for note, original in links if original == source_id]
    if (
        len(replacements) != 1
        or replacements[0] == source_id
        or replacements[0] not in expected
        or expected[replacements[0]][2] is not None
        or expected[replacements[0]][1] != expected[source_id][1]
        or expected[source_id][2] is not None
        or datetime.fromisoformat(invalid) <= datetime.fromisoformat(expected[source_id][1])
    ):
        raise RuntimeError("no unique valid replacement")
    verify(read, client, collection, expected, links)
    call(f"/memory/{source_id}", {"t_invalid": invalid}, method="PATCH")
    content, valid, _ = expected[source_id]
    expected[source_id] = (content, valid, invalid)
    verify(read, client, collection, expected, links)
