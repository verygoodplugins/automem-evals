"""Score a reader's proposed answer using only its question and packed inputs.

The scalar measures alignment with the local extractive model, not an empirical
probability of correctness. A missing score leaves the original answer alone.
"""

import math
import os
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

from local_reader import abstains, normalized
from reader_abstention import _valid


@lru_cache(maxsize=1)
def _load(directory):
    """Reuse the sibling's checksum-verified BERT tokenizer and CPU session."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "automem"))
    try:
        from automem.search.evidence_verifier import _load as load_verifier
    finally:
        sys.path.pop(0)
    return load_verifier(directory)


def _windows(tokenizer, query, answer_words, passages):
    """Pick up to two distinct source indices and one BERT window per source."""
    question = set(normalized(query).split())

    def overlap(text):
        words = set(normalized(text).split())
        return len(answer_words & words), len(question & words)

    ranked = sorted(
        range(len(passages)), key=lambda i: overlap(passages[i]), reverse=True
    )
    chosen = ranked[:2]
    packed = tokenizer.encode_batch([(query, passages[i]) for i in chosen])
    for index, encoding in zip(chosen, packed, strict=True):
        text = passages[index]

        def window_score(piece):
            visible = [
                offset
                for seq, offset in zip(piece.sequence_ids, piece.offsets)
                if seq == 1
            ]
            return (
                overlap(text[visible[0][0] : visible[-1][1]]) if visible else (-1, -1)
            )

        # The tokenizer retains character offsets into the original passage
        # for overflow windows, so late evidence keeps its correct citation.
        best = max([encoding, *encoding.overflowing], key=window_score)
        yield index, best


def _expected_f1(text, answer, encoding, start, end):
    """Softmax over whole-word spans of ≤24 WordPieces and the zero-credit CLS pair."""
    offsets = encoding.offsets
    context = [i for i, seq in enumerate(encoding.sequence_ids) if seq == 1]
    if not context:
        return None

    # A proposed number or identifier cannot be credited for a subword prefix.
    logits = [float(start[0]) + float(end[0])]
    overlaps = [0.0]
    size = sum(answer.values())
    for i in context:
        left = offsets[i][0]
        if left and text[left - 1].isalnum() and text[left].isalnum():
            continue
        for j in range(i, min(i + 24, context[-1] + 1)):
            right = offsets[j][1]
            if (
                right < len(text)
                and text[right - 1].isalnum()
                and text[right].isalnum()
            ):
                continue
            words = normalized(text[left:right]).split()
            common = sum((answer & Counter(words)).values())
            overlaps.append(2 * common / (size + len(words)))
            logits.append(float(start[i]) + float(end[j]))

    if len(logits) == 1:
        return None
    peak = max(logits)
    weights = [math.exp(logit - peak) for logit in logits]
    return math.fsum(w * f for w, f in zip(weights, overlaps, strict=True)) / math.fsum(
        weights
    )


def verify_answer(
    query: str, answer: str, passages: list[str]
) -> tuple[float, int] | None:
    """Return max expected normalized token F1 in [0,1] and original zero-based index."""
    if (
        not _valid(query, 320)
        or not _valid(answer, 1024)
        or abstains(answer)
        or not isinstance(passages, list)
        or not 1 <= len(passages) <= 100
        or not all(_valid(p, 16000) for p in passages)
    ):
        return None
    answer_counts = Counter(normalized(answer).split())
    if not answer_counts or not normalized(query):
        return None
    directory = os.getenv("AUTOMEM_VERIFIER_MODEL_DIR")
    if not directory:
        raise RuntimeError(
            "AUTOMEM_VERIFIER_MODEL_DIR must point to the local BERT model"
        )
    import numpy as np

    tokenizer, model = _load(directory)
    if len(tokenizer.encode("", query, add_special_tokens=False).ids) > 64:
        return None
    selected = list(_windows(tokenizer, query, set(answer_counts), passages))
    starts, ends = model.run(
        ["start_logits", "end_logits"],
        {
            key: np.asarray([getattr(e, attr) for _, e in selected], dtype=np.int64)
            for key, attr in [
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            ]
        },
    )
    if not np.isfinite(starts).all() or not np.isfinite(ends).all():
        return None
    scores = []
    for (index, encoding), start, end in zip(selected, starts, ends, strict=True):
        score = _expected_f1(passages[index], answer_counts, encoding, start, end)
        if score is None:
            return None
        scores.append((score, index))
    return max(scores, key=lambda item: item[0])
