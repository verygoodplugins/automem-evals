"""Opt-in downstream policies for an ordered list of AutoMem response texts."""

from answer_verification import verify_answer
from aware_packing import pack_aware
from local_reader import LIMIT
from reader_policy import prepare


def prompt(reader, query, documents, packing, *, check=False):
    if packing in ("baseline", "packing"):
        return prepare(
            reader, query, documents, packed=packing == "packing", check=check
        )
    if packing != "aware":
        raise ValueError("unknown packing method")
    prefix, _, suffix = reader.pack(query, [])

    def encode(text):
        return reader.tokenizer.encode(text, add_special_tokens=False).ids

    parts = pack_aware(query, documents, LIMIT - len(prefix) - len(suffix), encode)
    ids = tuple(prefix + [t for part in parts for t in part] + suffix)
    if len(parts) > 10 or len(ids) > LIMIT:
        raise ValueError("invalid packing budget")
    return dict(prompt=ids, passages=[reader.tokenizer.decode(part) for part in parts])


def should_decline(score, threshold):
    if not 0 <= threshold <= 1:
        raise ValueError("verification threshold must be in [0,1]")
    return score is not None and score < threshold


def answer(reader, query, documents, *, packing="baseline", threshold=None):
    """No gate by default. The passage index refers to the returned decoded excerpts."""
    plan = prompt(reader, query, documents, packing)
    draft = reader.generate(plan["prompt"])
    signal = (
        verify_answer(query, draft, plan["passages"]) if threshold is not None else None
    )
    score, index = signal or (None, None)
    rejected = threshold is not None and should_decline(score, threshold)
    return dict(
        answer="unknown" if rejected else draft,
        score=score,
        passage_index=index,
        passages=plan["passages"],
        rejected=rejected,
        input_tokens=len(plan["prompt"]),
    )
