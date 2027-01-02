"""Recount paired outcomes from the optional, hash-pinned local table."""

import argparse
import csv
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def summarize(rows):
    assert len(rows) == len({r["id"] for r in rows}) == 500
    for r in rows:
        assert r["gated"] == int(float(r["margin"]) >= 0.025)
        assert 0 < r["short_tokens"] <= r["full_tokens"]
        assert 0 < r["excerpt_tokens"] <= r["full_tokens"]
        assert 0 < r["excerpt_chars"] <= r["full_chars"]
        assert 0 <= r["cut"] <= r["no_extra_cut"] <= r["in10"] <= r["marked"]
        assert r["in3"] <= r["in10"]
        assert all(r[k] in (0, 1) for k in ("full", "short", "excerpt", "abstain"))
    sets = {
        "all": rows,
        "direct": [r for r in rows if r["kind"].startswith("single-session-")],
        "answerable": [r for r in rows if not r["abstain"]],
        "abstain": [r for r in rows if r["abstain"]],
        "first_hit": [r for r in rows if r["first"] and not r["abstain"]],
        "complete": [r for r in rows if r["all10"] and not r["abstain"]],
        "routed": [r for r in rows if r["gated"]],
    }
    for kind in sorted({r["kind"] for r in rows}):
        sets[kind] = [r for r in rows if r["kind"] == kind]
    assert len(sets["direct"]) == 156 and len(sets["answerable"]) == 470
    for name, group in sets.items():
        for policy in ("full", "short", "excerpt", "gated") + (
            ("lean",) if "lean" in rows[0] else ()
        ):
            answers = []
            tokens = 0
            turns = 0
            kept = 0
            for r in group:
                key = (
                    policy
                    if policy != "gated"
                    else ("excerpt" if r["gated"] else "full")
                )
                if key == "lean":
                    assert r["lean"] in (0, 1)
                    if r["gated"]:
                        assert 0 < r["lean_tokens"] <= r["excerpt_tokens"]
                    else:
                        assert (r["lean"], r["lean_tokens"]) == (
                            r["full"],
                            r["full_tokens"],
                        )
                answers.append((r["full"], r[key]))
                tokens += r[key + "_tokens"]
                if r["abstain"]:
                    continue
                present = (
                    r["in3"]
                    if key == "short"
                    else r["in10"] - (r["cut"] if key == "excerpt" else 0)
                )
                if key == "lean" and r["gated"]:
                    present -= r["no_extra_cut"]
                turns += present
                kept += int(present == r["marked"])
            yield dict(
                subset=name,
                policy=policy,
                n=len(group),
                passed=sum(b for a, b in answers),
                gained=sum(b > a for a, b in answers),
                lost=sum(b < a for a, b in answers),
                prompt_tokens=tokens,
                answerable=sum(not r["abstain"] for r in group),
                marked_turns_kept=turns,
                all_marked_kept=kept,
            )


def recount(path):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != (HERE / "LOCAL-SHA256SUMS").read_text().split()[0]
    ):
        raise ValueError("The local question table differs from the one scored")
    rows = [
        {k: int(v) if v.isdecimal() and k != "id" else v for k, v in row.items()}
        for row in csv.DictReader(raw.decode().splitlines())
    ]
    return [{k: str(v) for k, v in r.items()} for r in summarize(rows)]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for the recount")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("paired", type=Path)
    with (HERE / "comparison.csv").open(newline="", encoding="utf-8") as f:
        assert recount(cli.parse_args().paired) == list(csv.DictReader(f))
    print("Verified 500 questions across all policies.")
