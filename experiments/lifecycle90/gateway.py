"""Experimental client policy for current indirect contact queries with explicit links."""

import re

from pilot import measure

# Keep the intervention narrow. A generic people or project lookup should not trigger it.
PERSON = re.compile(r"\b(?:who|whom|whose|contact|owner|on[- ]call)\b", re.IGNORECASE)
INDIRECT = re.compile(
    r"\b(?:upstream|downstream|(?:service|system|gateway|integration) behind|underlying|powers?|backing|depends? on|relies on|dependency)\b",
    re.IGNORECASE,
)
TOKEN = re.compile(r"\b[\w-]+\b")


def proper_names(text):
    return {t.casefold() for t in TOKEN.findall(text) if len(t) > 1 and t[0].isupper()}


def anchors(query):
    # Only one unambiguous named subject. Ignore the first word and pronouns.
    return {
        t.casefold() for t in TOKEN.findall(query)[1:] if len(t) > 1 and t[0].isupper()
    }


def content(segment):
    memory = segment.get("memory") or {}
    return memory.get("content") or memory.get("summary") or ""


def row_words(row):
    return sum(len(content(x).split()) for x in (row, *(row.get("relations") or [])))


def support_count(row, names):
    text = content(row)
    if not names.intersection(proper_names(text)):
        return 0
    # The supporting pair must share another name, e.g. project -> service -> responder.
    # An ID-only stub is not evidence. Do not fetch hidden or superseded content.
    others = proper_names(text) - names
    return sum(
        1
        for rel in row.get("relations") or []
        if rel.get("type") == "RELATES_TO"
        and others.intersection(proper_names(content(rel)))
    )


def supports(row, names):
    return support_count(row, names) == 1


def direct_phrase(query, names, original):
    """Conservative veto when the request already has a literal subject phrase."""
    words = TOKEN.findall(query.casefold())
    phrases = {
        tuple(words[i : i + 3])
        for i in range(len(words) - 2)
        if names.intersection(words[i : i + 3])
    }
    for row in original:
        text = TOKEN.findall(content(row).casefold())
        if any(tuple(text[i : i + 3]) in phrases for i in range(len(text) - 2)):
            return True
    return False


def should_retry(query, mode, original):
    names = anchors(query)
    return bool(
        mode == "current"
        and PERSON.search(query)
        and INDIRECT.search(query)
        and len(names) == 1
        and not direct_phrase(query, names, original)
        and not any(supports(row, names) for row in original)
    )


def select(query, mode, original, candidates, budget=100):
    """Retain the first hit and fit one complete linked record inside the old word count."""
    if not original or not should_retry(query, mode, original):
        return original
    names = anchors(query)
    matches = [r for r in candidates for _ in range(support_count(r, names))]
    if len(matches) != 1 or matches[0]["id"] in {r["id"] for r in original}:
        return original
    bridge = matches[0]
    initial = measure(original, [], [], budget)[2]
    allowance = initial - row_words(bridge)
    prefix = []
    for row in original[:-1]:
        allowance -= row_words(row)
        if allowance < 0:
            break
        prefix.append(row)
    return [*prefix, bridge] if prefix else original
