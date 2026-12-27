"""Automatic semantic edges inside a single frozen, time-eligible corpus.

By default, mirror AutoMem's enrichment neighbor limit and cosine floor.
Scan the full corpus exactly to remove indexing and ingestion-order effects.
Lower min_cosine to test density, then compare union and mutual nominations
at the same floor to isolate hub pruning.

Enrichment's SIMILAR_TO is a system-only edge excluded from normal
expansion, so the HTTP experiment projects each pair onto one
authorable RELATES_TO with its cosine strength.
Recall traverses both directions. No question text or labels enter the graph.
"""

import heapq
import math

try:
    from math import sumprod
except ImportError:  # Python 3.10 and 3.11

    def sumprod(a, b):
        return math.fsum(x * y for x, y in zip(a, b, strict=True))


NEIGHBORS = 5
MIN_COSINE = 0.8


def semantic_graph(docs, vector, *, prune_hubs=False, min_cosine=MIN_COSINE):
    """Union of top-five neighbors, or mutual top-five when pruning hubs.

    Keep O(n * (dimensions + NEIGHBORS)) memory. Corpus order breaks exact
    similarity ties, independent of server-generated IDs. Write weaker edges
    first because the API selects recently updated relations first.
    """
    if not 0.5 <= min_cosine <= 1:
        raise ValueError("cosine floor outside selective expansion range")
    ids = list(docs)
    vectors = []
    neighbors = [[] for _ in ids]
    for i, key in enumerate(ids):
        raw = vector(docs[key])
        norm = math.hypot(*raw)
        if not math.isfinite(norm) or not norm:
            raise ValueError("semantic edges require finite nonzero vectors")
        unit = [value / norm for value in raw]
        for j, other in enumerate(vectors):
            score = min(sumprod(unit, other), 1.0)
            if score < min_cosine:
                continue
            for source, target in ((i, j), (j, i)):
                heap = neighbors[source]
                heapq.heappush(heap, (score, -target))
                if len(heap) > NEIGHBORS:
                    heapq.heappop(heap)
        vectors.append(unit)

    directed = {
        (i, -negative_j): score
        for i, heap in enumerate(neighbors)
        for score, negative_j in heap
    }
    pairs = {
        (score, min(i, j), max(i, j))
        for (i, j), score in directed.items()
        if not prune_hubs or (j, i) in directed
    }
    return [(ids[i], ids[j], "RELATES_TO", score) for score, i, j in sorted(pairs)]
