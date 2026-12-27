"""Offline thresholds and routing coverage on the eval seed. Diagnostics only."""

from audit import root, cache, dump, json
from live import embedder
from collections import Counter
import logging
import numpy as np
from automem.classification.memory_classifier import MemoryClassifier


def forbidden():
    raise RuntimeError("unexpected provider")


clf = MemoryClassifier(
    normalize_memory_type=forbidden,
    ensure_openai_client=forbidden,
    get_openai_client=forbidden,
    classification_model="unused",
    logger=logging.getLogger(__name__),
)
rows = [
    json.loads(line)
    for line in (root / "automem-evals/data/seed_memories/corpus_v1.embedded.jsonl")
    .read_text()
    .splitlines()
]
v = embedder(cache)


def classifier():
    # Ignore the supplied type to test the automatic route counterfactually.
    results = Counter()
    for r in rows:
        kind, _ = clf.classify(r["content"], use_llm=False)
        results[(r["type"], kind)] += 1
    return {
        "pairs": dict(sorted((a + " to " + b, n) for (a, b), n in results.items())),
        "would_try_provider": sum(n for (a, b), n in results.items() if b == "Memory"),
        "rule_agrees": sum(n for (a, b), n in results.items() if a == b),
        "rule_disagrees": sum(
            n for (a, b), n in results.items() if b != "Memory" and a != b
        ),
    }


def analyze(vec):
    x = np.array(vec, dtype=np.float64)
    x = x / np.linalg.norm(x, axis=1)[:, None]
    sim = x @ x.T
    np.fill_diagonal(sim, -np.inf)
    near = np.argsort(-sim, axis=1)[:, :5]
    stats = {
        "top_neighbor_percentiles_10_50_90": np.round(
            np.percentile(sim.max(axis=1), [10, 50, 90]), 3
        ).tolist(),
        "thresholds": {},
    }
    for cutoff in [0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9]:
        pairs = {
            (min(i, j), max(i, j))
            for i, nn in enumerate(near)
            for j in nn
            if sim[i, j] >= cutoff
        }
        stats["thresholds"][str(cutoff)] = {
            "undirected_pairs": len(pairs),
            "nodes": len(set(a for pair in pairs for a in pair)),
        }
    return stats


dump(
    "calibration",
    dict(
        snapshot=analyze([r["embedding"] for r in rows]),
        bge=analyze([v(r["content"]) for r in rows]),
        routing=classifier(),
    ),
)
