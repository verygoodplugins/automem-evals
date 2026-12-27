"""Pack retrieved dialogue while keeping the source speaker and session date."""

import math
import re
from collections import Counter
from dataclasses import dataclass

from context_packing import _STOP

_DATE = re.compile(r"^session date:", re.I)
_ROLE = re.compile(r"^(?:user|assistant|system):(?=\s|$)", re.I)
_NAME = re.compile(r"^[^\W\d_][\w .’'-]{0,48}:(?=\s|$)")
_TIME = re.compile(
    r"\b(?:today|yesterday|tomorrow|ago|last|next|week|month|year|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"january|february|march|april|may|june|july|august|september|"
    r"october|november|december|\d{4}|\d+[/-]\d+)\b",
    re.I,
)


def _terms(text):
    return set(re.findall(r"\w+", text.casefold()))


def _turns(text):
    """Treat headings in multiline assistant/user messages as message text."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    pattern = _ROLE if any(_ROLE.match(line) for line in lines) else _NAME
    date = speaker = ""
    words = []
    for line in lines:
        label = pattern.match(line)
        if label or _DATE.match(line):
            if words:
                yield date, speaker, words
            words = []
            if not label or _DATE.match(line):
                date, speaker = line, ""
                continue
            speaker = label[0]
            line = line[label.end() :]
        words.extend(line.split())
    if words:
        yield date, speaker, words


@dataclass
class _Turn:
    date: str
    label: str
    words: list[str]
    start: int
    matches: set[str]
    bonus: float

    def render(self, begin, end):
        return " ".join([self.label, *self.words[begin:end]]).strip()


def pack_aware(query, documents, budget, encode):
    """Rank turns by topic, speaker and time. Charge every header to the budget."""
    if budget <= 0:
        return []
    docs = [list(_turns(text)) for text in documents]
    terms = _terms(query)
    speakers = {token for doc in docs for _, name, _ in doc for token in _terms(name)}
    named = terms & speakers
    if not named and terms & {"i", "me", "my", "mine"}:
        named = {"user"}
    temporal = bool(
        terms & {"when", "date", "time", "before", "after", "long", "recent", "latest"}
        or _TIME.search(query)
    )
    wanted = terms - _STOP - speakers - {"me", "my", "mine", "s", "t"}
    freq = Counter()
    for doc in documents:
        freq.update(wanted & _terms(doc))
    weight = {term: 1 + math.log(len(documents) / n) for term, n in freq.items()}

    def value(matches):
        return math.fsum(weight[t] for t in matches)

    turns = {}
    for d, doc in enumerate(docs):
        for i, (date, label, words) in enumerate(doc):
            # Overlapping windows avoid favoring long assistant responses.
            starts = list(range(0, max(0, len(words) - 48), 24)) + [
                max(0, len(words) - 48)
            ]
            windows = []
            for start in starts:
                text = " ".join(words[start : start + 48])
                matches = _terms(text) & wanted
                bonus = 0.6 if temporal and _TIME.search(text) else 0
                windows.append((value(matches) + bonus, start, matches, bonus))
            _, start, matches, bonus = max(windows, key=lambda w: w[0])
            if named & _terms(label):
                bonus += 1
            if temporal:
                bonus += value(wanted & _terms(date))
            turns[d, i] = _Turn(date, label, words, start, matches, bonus)

    covered, sources, used = set(), set(), set()

    def priority(key):
        turn = turns[key]
        return (
            value(turn.matches)
            + value(turn.matches - covered)
            + turn.bonus
            + (0.75 if key[0] not in sources else 0)
        )

    output = {}
    while turns and budget and len(output) < 10:
        d, i = max(turns, key=priority)
        anchor = turns.pop((d, i))
        header = anchor.date + "\n" if anchor.date else ""
        begin = anchor.start
        end = min(len(anchor.words), begin + 48)
        body = anchor.render(begin, end)
        fingerprint = (header + body).casefold()
        if fingerprint in used:
            continue
        ids = encode(header + body)
        if len(ids) > budget:
            # Keep speaker and date intact even for the final partial turn.
            focus = next(
                (k for k in range(begin, end) if _terms(anchor.words[k]) & wanted),
                begin,
            )
            while end - begin > 1 and len(ids) > budget:
                width = (end - begin) // 2
                begin = max(begin, min(focus - width // 3, end - width))
                end = begin + width
                body = anchor.render(begin, end)
                ids = encode(header + body)
        if not ids or len(ids) > budget:
            continue
        used.add(fingerprint)
        covered.update(anchor.matches)
        sources.add(d)
        # Keep contiguous text only, and never cross a session boundary.
        first = i
        for j in (i + 1, i - 1):
            neighbor = turns.get((d, j))
            if not neighbor or neighbor.date != anchor.date:
                continue
            if (j > i and end < len(anchor.words)) or (j < i and begin):
                continue
            n = len(neighbor.words)
            if n > 24:
                continue  # Let longer turns compete on their own query match.
            adjacent = neighbor.render(0, n)
            key = (header + adjacent).casefold()
            if key in used:
                continue
            joined = body + "\n" + adjacent if j > i else adjacent + "\n" + body
            combined = encode(header + joined)
            if combined and len(combined) <= budget:
                first = min(first, j)
                body, ids = joined, combined
                used.add(key)
                del turns[d, j]
                covered.update(neighbor.matches)
        output[d, first] = ids
        budget -= len(ids)
    return [output[key] for key in sorted(output)]
