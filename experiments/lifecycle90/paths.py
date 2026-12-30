"""Resolve competing caller-visible paths. No fixture, score or source IDs as features."""

from gateway import (
    INDIRECT,
    PERSON,
    TOKEN,
    anchors,
    content,
    direct_phrase,
    row_words,
    supports,
)
from pilot import measure


def terms(query):
    return {w for w in TOKEN.findall(query.casefold()) if len(w) >= 4} - anchors(query)


def eligible(query, mode, original):
    return (
        mode == "current"
        and len(anchors(query)) == 1
        and PERSON.search(query) is not None
        and INDIRECT.search(query) is not None
        and not direct_phrase(query, anchors(query), original)
    )


def matches(row, words, typed):
    return any(
        (not typed or edge.get("type") == "PART_OF")
        and words.intersection(TOKEN.findall(content(edge).casefold()))
        for edge in row.get("relations") or []
    )


def needs_search(query, mode, original, typed):
    if not eligible(query, mode, original):
        return False
    # A linked service in the first page could belong to a different subsystem.
    linked = [row for row in original if supports(row, anchors(query))]
    return not linked or (
        any(
            sum(bool(content(edge)) for edge in row.get("relations") or []) >= 2
            for row in linked
        )
        and not any(matches(row, terms(query), typed) for row in linked)
    )


def resolve(query, mode, original, previous, wider, typed):
    """Break ties only. Retain the previous policy for one path or missing evidence."""
    if not original or not needs_search(query, mode, original, typed):
        return previous
    pool = {r["id"]: r for r in [*wider, *original] if supports(r, anchors(query))}
    if len(pool) < 2:
        return previous
    selected = [r for r in pool.values() if matches(r, terms(query), typed)]
    if len(selected) != 1 or selected[0]["id"] in {r["id"] for r in original}:
        return previous
    chosen = selected[0]
    remaining = measure(previous, [], [])[2] - row_words(chosen)
    prefix = []
    for row in original[:-1]:
        remaining -= row_words(row)
        if remaining < 0:
            break
        prefix.append(row)
    return [*prefix, chosen] if prefix else previous
