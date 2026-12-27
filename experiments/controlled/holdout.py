"""New topics and entities for evaluating frozen score gates separately from development."""

import argparse
import json
from pathlib import Path
from fixture import CUTOFF
from live import embedder, recall, write
from metrics import gates
from stack import stack

# Each document gets one literal query, one paraphrase and one near miss.
CASES = [
    (
        "Lake Hall opens for rehearsals at 7pm.",
        "When does Lake Hall open for rehearsals?",
        "What time may musicians enter the lakeside venue?",
        "Who owns Lake Hall?",
    ),
    (
        "Pia commutes by ferry to her office.",
        "How does Pia commute?",
        "How does Pia get to work?",
        "Where is Pia's office?",
    ),
    (
        "Quartz invoices are due in fourteen days.",
        "When are Quartz invoices due?",
        "How much time do I get to settle a Quartz bill?",
        "Who approves Quartz invoices?",
    ),
    (
        "Orchid packaging must be compostable.",
        "What packaging must Orchid use?",
        "Which environmental requirement applies to Orchid wrapping?",
        "Who designed the Orchid packaging?",
    ),
    (
        "Anya hosts the ocean science podcast.",
        "Who hosts the ocean science podcast?",
        "Whose voice presents the marine research show?",
        "When is Anya's birthday?",
    ),
    (
        "The studio piano is tuned each November.",
        "When is the studio piano tuned?",
        "In what month is the keyboard serviced?",
        "What brand is the studio piano?",
    ),
    (
        "Lockbox RQ-29 holds the silver key.",
        "What is in lockbox RQ-29?",
        "Where is the silver key kept?",
        "What is in lockbox RQ-290?",
    ),
    (
        "Kenji avoids almonds in desserts.",
        "What does Kenji avoid in desserts?",
        "Which nut should be omitted from Kenji's cake?",
        "What is Kenji's favorite cake?",
    ),
    (
        "Carmen reserves the atrium for Friday yoga.",
        "Where does Carmen hold Friday yoga?",
        "Where can I attend Carmen's stretching class?",
        "Who is Carmen's substitute?",
    ),
    (
        "Glacier support requests go to Marta.",
        "Who handles Glacier support requests?",
        "Who should I ask for help with Glacier?",
        "What is Marta's salary?",
    ),
    (
        "Dax plants carrots in early March.",
        "When does Dax plant carrots?",
        "When does Dax sow the orange root vegetable?",
        "Where does Dax buy carrot seed?",
    ),
    (
        "Blue rail passes expire after six rides.",
        "How many rides are on blue rail passes?",
        "When is the blue transit card used up?",
        "How much does a blue rail pass cost?",
    ),
]
UNRELATED = [
    "Where was the telescope built?",
    "Is the canyon open to visitors?",
    "How do I reset my PIN?",
    "Can I bring a dog on the flight?",
    "How do I install a new tire?",
    "What is the mass of Venus?",
]


def run(cache):
    vector = embedder(cache)
    docs = {i: row[0] for i, row in enumerate(CASES)}
    probes = [
        (category, case[j], i if j != 3 else None)
        for i, case in enumerate(CASES)
        for j, category in enumerate(["literal", "paraphrase", "near-miss"], 1)
    ]
    probes.extend(("unrelated", q, None) for q in UNRELATED)
    summary = {}
    with stack("cold", cache) as call:
        ids = write(call, vector, docs, dict.fromkeys(docs, CUTOFF), "holdout")
        for cat, q, target in probes:
            rows, _ = recall(call, vector, q, ids, "holdout", CUTOFF, 12)
            adaptive, _ = recall(
                call, vector, q, ids, "holdout", CUTOFF, 12, adaptive=True
            )
            policies = {
                "direct": list(rows),
                "server-adaptive": list(adaptive),
                **gates(q, rows, docs),
            }
            for i in range(1, 11):
                policies[f"floor-{i/10:.1f}"] = [k for k in rows if rows[k] >= i / 10]
            for name, keys in policies.items():
                entry = summary.setdefault(name, {}).setdefault(
                    cat, dict(n=0, passed=0, returned=0)
                )
                entry["n"] += 1
                entry["passed"] += int(
                    target in keys[:5] if target is not None else not keys
                )
                entry["returned"] += len(keys[:5])
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.write_text(json.dumps(run(args.cache), indent=2) + "\n")
