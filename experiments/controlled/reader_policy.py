"""Optional policies for one local reader request. Retrieval is left untouched."""

from time import perf_counter

from context_packing import pack_evidence
from local_reader import LIMIT
from reader_abstention import WEAK_PREFIX, assess_support


def prepare(reader, query, documents, *, packed=False, check=False):
    """Build and optionally assess only the passages the reader can see."""
    start = perf_counter()
    if packed:
        prefix, _, suffix = reader.pack(query, [])

        def encode(t):
            return reader.tokenizer.encode(t, add_special_tokens=False).ids

        parts = pack_evidence(
            query, documents, LIMIT - len(prefix) - len(suffix), encode
        )
    else:
        prefix, parts, suffix = reader.pack(query, documents)
    body = [token for part in parts for token in part]
    prompt = tuple(prefix + body + suffix)
    pack_ms = 1000 * (perf_counter() - start)
    if len(prompt) > LIMIT or (packed and len(parts) > 10):
        raise ValueError("invalid packing budget")
    start = perf_counter()
    passages = [reader.tokenizer.decode(part) for part in parts]
    status = assess_support(query, passages) if check else "unchecked"
    check_ms = 1000 * (perf_counter() - start) if check else 0
    warning = prompt
    if status == "weak":
        instruction = reader.tokenizer.encode(WEAK_PREFIX, add_special_tokens=False).ids
        if len(instruction) > len(prefix):
            raise ValueError("warning displaces evidence")
        warning = tuple(instruction + body + suffix)
    return dict(
        prompt=prompt,
        warning=warning,
        passages=passages,
        signal=status,
        pack_ms=pack_ms,
        check_ms=check_ms,
    )


def answer(reader, query, documents, *, packed=False, abstention="off"):
    """Generate from ordered visible texts, with optional warning or diagnostic veto."""
    if abstention not in {"off", "warn", "veto"}:
        raise ValueError("unsupported abstention policy")
    plan = prepare(reader, query, documents, packed=packed, check=abstention != "off")
    ids = plan["warning"] if abstention == "warn" else plan["prompt"]
    veto = abstention == "veto" and plan["signal"] == "weak"
    return dict(
        answer="unknown" if veto else reader.generate(ids),
        signal=plan["signal"],
        input_tokens=0 if veto else len(ids),
        vetoed=veto,
    )
