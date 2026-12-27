"""Synthetic update, dependency and paired action controls. No upstream planner or LLM."""

import re
import unicodedata


def exact_id(identifier, text):
    def norm(s):
        return unicodedata.normalize("NFKC", s).casefold()

    return bool(
        re.search(
            r"(?<![\w-])" + re.escape(norm(identifier)) + r"(?![\w-])", norm(text)
        )
    )


def update(rows, subject, field, value, mode):
    """Structured claims have explicit writer-supplied subjects and fields."""
    new = (subject, field, value)
    kept = []
    for row in rows:
        if not any(claim[:2] == new[:2] for claim in row):
            kept.append(row)
        elif mode == "selective":
            kept.append([new if claim[:2] == new[:2] else claim for claim in row])
    if mode != "selective":
        kept.append([new])
    return kept


def valid(node, supports, revoked, visiting=frozenset()):
    """OR of ANDs over version IDs. Fail closed on cycles or missing provenance."""
    if node in revoked or node in visiting or node not in supports:
        return False
    return any(
        all(valid(parent, supports, revoked, visiting | {node}) for parent in proof)
        for proof in supports[node]
    )


def dependency_trial():
    # A and B independently justify expedited service. C requires both.
    supports = {
        "a": [()],
        "b": [()],
        "priority": [("a",)],
        "escalate": [("priority",)],
        "notify": [("escalate",)],
        "backup": [("b",)],
        "alternative": [("a",), ("b",)],
        "joint": [("a", "b")],
    }
    keys = set(supports) - {"a", "b"}
    report = {}
    for mode in ("direct", "recursive", "verify", "read-time"):
        stale = suppressed = checks = 0
        for expired in [set(), {"a"}, {"b"}, {"a", "b"}]:
            expected = set()
            if "a" not in expired:
                expected.update(["priority", "escalate", "notify"])
            if "b" not in expired:
                expected.add("backup")
            if len(expired) < 2:
                expected.add("alternative")
            if not expired:
                expected.add("joint")
            blocked = set(expired)
            if mode in ("recursive", "verify"):
                while True:
                    before = len(blocked)
                    blocked.update(
                        k
                        for k in keys
                        if any(blocked.intersection(p) for p in supports[k])
                    )
                    if len(blocked) == before:
                        break
            served = keys - blocked
            if mode in ("verify", "read-time"):
                to_check = keys if mode == "read-time" else keys & blocked
                checks += len(to_check)
                served = (served - to_check) | {
                    k for k in to_check if valid(k, supports, expired)
                }
            stale += len(served - expected)
            suppressed += len(expected - served)
        report[mode] = dict(
            decisions=4 * len(keys), stale=stale, suppressed=suppressed, checks=checks
        )
    return report


def compound_trial():
    row = [
        ("Sarah", "home", "Toronto"),
        ("Sarah", "employer", "Stripe"),
        ("Sarah", "spouse", "Jamie"),
    ]
    out = {}
    for mode in ["whole", "atomic", "selective"]:
        results = []
        for i, claim in enumerate(row):
            rows = [[c] for c in row] if mode == "atomic" else [row]
            replacement = (*claim[:2], ["Vancouver", "Beacon", "Robin"][i])
            result = update(rows, *replacement, mode)
            results.append(
                {c for r in result for c in r} == (set(row) - {claim}) | {replacement}
            )
        out[mode] = sum(results)
    return out


def action_score(pairs):
    """Both histories must pass each stage. A missing call is a failed action."""
    if not pairs:
        raise ValueError("no pairs")
    counts = dict(evidence=0, interpretation=0, action=0)
    for pair in pairs:
        if len(pair) != 2 or pair[0]["expected_call"] == pair[1]["expected_call"]:
            raise ValueError("two contrasting histories required")
        counts["evidence"] += all(r["target"] in r["returned"] for r in pair)
        counts["interpretation"] += all(r["read"] == r["fact"] for r in pair)
        counts["action"] += all(r["call"] == r["expected_call"] for r in pair)
    return dict(n=len(pairs), **counts)
