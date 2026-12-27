"""Experimental single-request reader with optional context cues and draft ranking."""

from answer_rerank import rerank
from context_packing import pack_evidence
from local_reader import LIMIT
from selective_context import pack_selective

ALTERNATE = "Extract the shortest answer to the question from this conversation. Say unknown if unsupported. Context:"


def plan(reader, query, documents, *, packing="original", dates=None):
    """Build the reader-visible body once for both decoder instructions."""

    def encode(text):
        return reader.tokenizer.encode(text, add_special_tokens=False).ids

    if packing == "original":
        prefix, parts, suffix = reader.pack(query, documents)
    else:
        prefix, _, suffix = reader.pack(query, [])
        budget = LIMIT - len(prefix) - len(suffix)
        if packing == "prior":
            parts = pack_evidence(query, documents, budget, encode)
        elif packing == "selective":
            parts = pack_selective(query, documents, budget, encode, dates=dates)
        else:
            raise ValueError("unknown packing method")
    body = [token for part in parts for token in part] + suffix
    ids = tuple(prefix + body)
    alternate = tuple(encode(ALTERNATE) + body)
    if max(len(ids), len(alternate)) > LIMIT:
        raise ValueError("reader budget exceeded")
    return ids, alternate, [reader.tokenizer.decode(part) for part in parts]


def answer(reader, query, documents, *, dates=None, packing="original", rank=False):
    """Use ordered top-level texts and their timestamps. Defaults preserve the original reader."""
    ids, alternate, passages = plan(
        reader, query, documents, packing=packing, dates=dates
    )
    drafts = [reader.generate(ids)]
    if rank:
        drafts.append(reader.generate(alternate))
    chosen = rerank(query, drafts, passages) if rank else 0
    return dict(
        answer=drafts[chosen],
        selected=chosen,
        input_tokens=len(ids),
        decodes=len(drafts),
    )
