"""Add missing source cues after retrieval and ordinary evidence selection."""

import re
from datetime import datetime

from aware_packing import _DATE, _NAME, _ROLE
from context_packing import _chunks, _runs, _select, _STOP, pack_evidence

_TEMPORAL = re.compile(
    r"\b(?:when|date|time|before|after|earlier|later|first|last|latest|recently|"
    r"ago|since|until|yesterday|tomorrow|today|how long|(?:day|week|month|year|hour)s?|"
    r"\d{4})\b",
    re.I,
)
_SPEAKER = re.compile(
    r"\b(?:who|whose|whom|speaker|said|told|asked|mentioned|suggested|"
    r"(?:did|do|does) \w+ (?:say|tell|ask|mention|suggest))\b",
    re.I,
)


def _date(value):
    """Use only the calendar day actually supplied by the source."""
    if not value:
        return ""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()


def _metadata(document, date):
    """One entry per baseline chunk. Keep exact source identity across repeats."""
    lines = document.split("\n")
    roles = any(_ROLE.match(line.strip()) for line in lines)
    speaker = ""
    stamp = ""
    dated = False
    for line in lines:
        text = line.strip()
        header = None if roles and speaker else _DATE.match(text)
        label = (_ROLE if roles else _NAME).match(text)
        if header:
            stamp = text[header.end() :].strip()
            dated = True
            speaker = ""
        elif label:
            speaker = label[0]
        for i, chunk in enumerate(_chunks(line)):
            # An intact start of a turn already identifies the speaker.
            missing = "" if not i and label else speaker
            yield chunk, (stamp if dated else date) if not header else "", missing


def pack_selective(query, documents, budget, encode, *, dates=None):
    """Keep baseline source choices and order. Only enrich temporal or speaker queries."""
    time = bool(_TEMPORAL.search(query))
    speaker = bool(_SPEAKER.search(query))
    if dates is not None and len(dates) != len(documents):
        raise ValueError("one date per source required")
    if not (time or speaker) or budget <= 0:
        return pack_evidence(query, documents, budget, encode)

    selected = _select(query, documents, budget, encode)
    runs = _runs(selected)
    priority = {key: i for i, key in enumerate(selected)}
    metadata = {
        d: list(_metadata(documents[d], _date(dates[d]) if time and dates else ""))
        for d in {run[0][0] for run in runs}
    }
    wanted = set(re.findall(r"\w+", query.casefold())) - _STOP
    slack = budget - sum(map(len, selected.values()))
    prefixes = {}
    # Trim only low-priority passage ends. Retain every selected chunk,
    # its label and its last topical term. Never truncate a source cue.
    tails = {}
    for run in runs:
        d, i = run[-1]
        chunk = metadata[d][i][0]
        ids = selected[d, i]
        if _DATE.match(chunk) or len(encode(chunk)) != len(ids):
            continue  # The baseline already cropped this final match.
        label = _NAME.match(chunk)
        protect = max(
            (m.end() for m in re.finditer(r"\w+", chunk) if m[0].casefold() in wanted),
            default=0,
        )
        if label:
            protect = max(protect, label.end())
        tails[d, i] = max(
            0, len(ids) - max(8, len(encode(chunk[:protect])) if protect else 0)
        )
    trim = min(budget // 10, sum(tails.values()))
    room = slack + trim
    for run in sorted(runs, key=lambda r: min(priority[key] for key in r)):
        d, i = run[0]
        chunk, stamp, role = metadata[d][i]
        if len(encode(chunk)) != len(selected[d, i]):
            continue
        cues = []
        if time and stamp:
            cues.append(stamp)
        if speaker and role:
            cues.append(role)
        if not cues:
            continue
        prefix = encode(" ".join(cues) + "\n")
        if len(prefix) <= room:
            prefixes[d, i] = prefix
            room -= len(prefix)
    needed = trim - room
    for key in sorted(tails, key=priority.get, reverse=True):
        if needed <= 0:
            break
        cut = min(needed, tails[key])
        if cut:
            del selected[key][-cut:]
            needed -= cut
    return [
        prefixes.get(run[0], []) + [token for key in run for token in selected[key]]
        for run in runs
    ]
