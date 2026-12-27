"""Offline evaluation of frozen outputs. A judge receives only anonymous packets and references."""

import json
import random
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime

from .sample import new_private_dir, save

FLIP = {"A": "B", "B": "A", "tie": "tie", "insufficient": "insufficient"}


def evidence(case, packet, clock, versions):
    """Literal span coverage in MCP text, independent of any generative reader."""
    review = case["review_only"]
    sources = {
        v["label"]: v["body"]
        for v in versions
        if datetime.fromisoformat(v["available_at"]) <= datetime.fromisoformat(clock)
    }
    hits = 0
    text = "\n".join(b["text"] for b in packet["content"])
    for fact in review["required_facts"]:
        span = fact["span"]
        if not span.strip() or span not in sources[fact["source"]]:
            raise ValueError("unverified or unavailable reference")
        hits += int(span in text)
    return {
        "required": len(review["required_facts"]),
        "supported": hits,
        "history_supported": hits
        if case["tool_args"].get("state_mode") == "history"
        else 0,
        "stale": sum(span in text for span in review.get("stale_evidence_to_flag", [])),
        "prohibited": sum(span in text for span in review.get("forbidden_claims", [])),
        "wrong_scope": sum(
            row["memory_id"] in review.get("wrong_scope_ids", [])
            for row in packet["structuredContent"]["results"]
        ),
    }


def reader(case, packet, clock, read):
    """A fixed reader sees the same channel as the evidence scorer. No reference or later replies."""
    visible = "\n".join(b["text"] for b in packet["content"])
    answer = read(
        {"clock": clock, "intent": case["intent_before_call"], "quoted_packet": visible}
    )
    if type(answer.get("abstain")) is not bool or not isinstance(
        answer.get("answer"), str
    ):
        raise ValueError("invalid answer")
    quotes = answer.get("quotes")
    if (
        not isinstance(quotes, list)
        or not all(isinstance(s, str) and s.strip() and s in visible for s in quotes)
        or (not answer["abstain"] and not quotes)
    ):
        raise ValueError("unsupported reader citation")
    return answer


def blinded(pair, swap):
    if pair.get("split") == "sealed":
        raise ValueError("sealed pairs reserved for finalists")
    if not all(
        isinstance(pair[k], str) for k in ("A", "B", "clock", "intent_before_call")
    ):
        raise ValueError("expected anonymous text and a pre-call intent")
    review = pair["review_only"]
    if (
        not all(
            isinstance(f[k], str)
            for f in review["required_facts"]
            for k in ("fact", "span")
        )
        or not all(
            isinstance(x, str)
            for key in ("forbidden_claims", "stale_evidence_to_flag")
            for x in review.get(key, [])
        )
        or type(review.get("answerable", True)) is not bool
    ):
        raise ValueError("malformed references")
    return deepcopy(
        {
            "intent": pair["intent_before_call"],
            "clock": pair["clock"],
            "required_facts": [
                {k: f[k] for k in ("fact", "span")} for f in review["required_facts"]
            ],
            "forbidden_claims": review.get("forbidden_claims", []),
            "stale_evidence_to_flag": review.get("stale_evidence_to_flag", []),
            "answerable": review.get("answerable", True),
            "A": pair["B" if swap else "A"],
            "B": pair["A" if swap else "B"],
        }
    )


def human_forms(pairs, destination, seed=20261227):
    """Keep the key and evaluation inputs separate from the human review form."""
    rng = random.Random(seed)
    order = [(i, s) for i in range(len(pairs)) for s in (False, True)]
    rng.shuffle(order)
    forms = [
        dict(
            index=n,
            **blinded(pairs[i], swap),
            verdict=None,
            quotes=[],
            missing=[],
            stale=[],
        )
        for n, (i, swap) in enumerate(order)
    ]
    out = new_private_dir(destination)
    save(out / "review.json", forms)
    save(out / "key.json", order)


def verdict(payload, decision):
    if not isinstance(decision, dict) or decision.get("verdict") not in FLIP:
        raise ValueError("invalid preference")
    for field in ("missing", "stale"):
        if not isinstance(decision.get(field), list) or not all(
            isinstance(s, str) for s in decision[field]
        ):
            raise ValueError("invalid rationale")
    quotes = decision.get("quotes")
    if not isinstance(quotes, list) or (
        decision["verdict"] != "insufficient" and not quotes
    ):
        raise ValueError("no supporting quotes")
    cited = set()
    for quote in quotes:
        side, span = quote["side"], quote["span"]
        if (
            side not in ("A", "B")
            or not isinstance(span, str)
            or not span.strip()
            or span not in payload[side]
        ):
            raise ValueError("unsupported quote")
        cited.add(side)
    if decision["verdict"] in ("A", "B") and decision["verdict"] not in cited:
        raise ValueError("winner not cited")
    return decision["verdict"]


def load_gold(pairs, directory):
    """Use only internally consistent, quote-checked, independently reviewed pairs."""
    key = json.loads((directory / "key.json").read_text())
    forms = json.loads((directory / "review.json").read_text())
    if sorted(map(tuple, key)) != [
        (i, swap) for i in range(len(pairs)) for swap in (False, True)
    ]:
        raise ValueError("review key mismatch")
    if sorted(r["index"] for r in forms) != list(range(len(key))):
        raise ValueError("incomplete review")
    checked = deepcopy(pairs)
    labels = {}
    for form in forms:
        i, swap = key[form["index"]]
        expected = blinded(checked[i], swap)
        if any(form[k] != v for k, v in expected.items()):
            raise ValueError("review evidence changed")
        label = verdict(expected, form)
        label = FLIP[label] if swap else label
        if labels.setdefault(i, label) != label:
            raise ValueError("human disagreement requires adjudication")
        checked[i]["gold"] = label
    return checked


def calibrate(pairs, judge):
    """Blind and reverse every comparison. Quantify disagreement and session-clustered uncertainty."""
    counts = Counter()
    sessions = defaultdict(list)
    for pair in deepcopy(pairs):
        if pair.get("split") == "sealed" or pair["gold"] not in FLIP:
            raise ValueError("calibration requires reviewed, non-sealed cases")
        votes = []
        for swap in (False, True):
            payload = blinded(pair, swap)
            decision = judge(deepcopy(payload))
            try:
                vote = verdict(payload, decision)
                votes.append(FLIP[vote] if swap else vote)
            except (KeyError, TypeError, ValueError):
                counts["invalid_decisions"] += 1
        counts["pairs"] += 1
        if len(votes) != 2:
            counts["incomplete_pairs"] += 1
        elif votes[0] != votes[1]:
            counts["order_sensitive"] += 1
        else:
            counts[votes[0]] += 1
            counts["stable_matches"] += int(votes[0] == pair["gold"])
        sessions[pair["group"]].append(votes == [pair["gold"], pair["gold"]])
    if not sessions:
        raise ValueError("no calibration pairs")
    groups = list(sessions.values())
    rng = random.Random(20261227)
    boot = []
    for _ in range(1000):
        sampled = rng.choices(groups, k=len(groups))
        boot.append(sum(map(sum, sampled)) / sum(map(len, sampled)))
    boot.sort()
    return dict(
        counts,
        groups=len(groups),
        agreement=counts["stable_matches"] / len(pairs),
        session_bootstrap_95=[boot[24], boot[974]],
    )


def fixture():
    """Twenty fictional verdict controls. No model or human-calibration claim."""
    pair_types = [
        ("ok", "stale", "A"),
        ("missing", "ok", "B"),
        ("ok", "ok", "tie"),
        ("missing", "missing", "insufficient"),
        ("stale", "ok", "B"),
    ]
    for n in range(4):
        values = {
            "ok": f"Permit O-{42 + n}",
            "stale": f"Permit O-{11 + n}",
            "missing": "Unknown",
        }
        for left, right, gold in pair_types:
            yield {
                "group": str(n),
                "intent_before_call": "What is the current permit?",
                "clock": "2026-03-05T14:00:00Z",
                "review_only": {
                    "required_facts": [
                        {"fact": "Current permit", "span": values["ok"]}
                    ],
                    "forbidden_claims": [values["stale"]],
                },
                "A": values[left],
                "B": values[right],
                "gold": gold,
            }


def literal(payload):
    good = [
        side
        for side in ("A", "B")
        if payload["required_facts"][0]["span"] == payload[side]
    ]
    return {
        "verdict": good[0] if len(good) == 1 else "tie" if good else "insufficient",
        "quotes": [{"side": side, "span": payload[side]} for side in good],
        "missing": [side for side in ("A", "B") if side not in good],
        "stale": [
            side for side in ("A", "B") if payload[side] in payload["forbidden_claims"]
        ],
    }


if __name__ == "__main__":
    print(json.dumps(calibrate(list(fixture()), literal), indent=2))
