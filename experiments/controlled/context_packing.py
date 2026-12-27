"""Pack only retrieved text into a fixed reader budget without a learned reranker."""

import math
import re
from collections import Counter
from collections.abc import Callable

_STOP = set(
    "a an the and or in to at for of on from by is are was were do did does "
    "how what where when which whom whose who why this that my i you".split()
)


def _chunks(document):
    """Split at sentence or turn boundaries, including long unpunctuated turns."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", document):
        words = sentence.split()
        for i in range(0, len(words), 24):
            yield " ".join(words[i : i + 24])


def pack_evidence(
    query: str, documents: list[str], budget: int, encode: Callable[[str], list[int]]
) -> list[list[int]]:
    """Allocate across sources by query coverage and restore the original reading order."""
    selected = _select(query, documents, budget, encode)
    return [
        [token for key in run for token in selected[key]] for run in _runs(selected)
    ]


def _runs(selected):
    """Contiguous chunk coordinates in source order. Never cross a missing chunk."""
    runs = []
    previous = None
    for doc, index in sorted(selected):
        if previous != (doc, index - 1):
            runs.append([])
        runs[-1].append((doc, index))
        previous = doc, index
    return runs


def _select(query, documents, budget, encode):
    """Preserve (source, chunk) coordinates and selection priority for attribution."""
    if budget <= 0:
        return {}
    wanted = set(re.findall(r"\w+", query.casefold())) - _STOP
    chunks = [list(_chunks(text)) for text in documents]
    matches = {}
    frequency = Counter()
    for doc, parts in enumerate(chunks):
        seen = set()
        for index, text in enumerate(parts):
            terms = wanted.intersection(re.findall(r"\w+", text.casefold()))
            matches[doc, index] = terms
            seen.update(terms)
        frequency.update(seen)

    weights = {t: 1 + math.log(len(documents) / n) for t, n in frequency.items()}
    covered, sources, used = set(), set(), set()
    selected = {}

    def priority(key):
        # Discount repeated terms and reward a new source. Resolve ties by input order.
        terms = matches[key]
        relevance = math.fsum(weights[t] * (0.5 if t in covered else 1) for t in terms)
        return relevance + (0.75 if key[0] not in sources else 0)

    runs = 0
    while budget and matches and runs < 10:
        candidates = (
            key for key in matches if chunks[key[0]][key[1]].casefold() not in used
        )
        anchor = max(candidates, key=priority, default=None)
        if anchor is None:
            break
        doc, index = anchor
        # Anchor first. Give immediate neighbors a chance to supply the answer
        # or antecedent before selecting more independent hits.
        for pos in (index, index + 1, index - 1):
            key = doc, pos
            if key not in matches or not budget:
                continue
            text = chunks[doc][pos]
            fingerprint = text.casefold()
            if fingerprint in used:
                del matches[key]
                continue
            ids = encode(text)
            if not ids:
                del matches[key]
                if pos == index:
                    break
                continue
            if len(ids) > budget:
                if pos != index:
                    continue
                # Center a final partial passage on its first query match.
                hit = next(
                    (m for m in re.finditer(r"\w+", text) if m[0].casefold() in wanted),
                    None,
                )
                focus = len(encode(text[: hit.start()])) if hit else 0
                start = min(len(ids) - budget, max(0, focus - budget // 3))
                ids = ids[start : start + budget]
            # New anchors start a run; neighbors can extend or join runs.
            runs += (
                1 - int((doc, pos - 1) in selected) - int((doc, pos + 1) in selected)
            )
            selected[key] = ids
            budget -= len(ids)
            used.add(fingerprint)
            covered.update(matches.pop(key))
            sources.add(doc)

    return selected
