"""Local support signal using only the passages that survived reader packing."""

import math
import sys
from functools import lru_cache
from pathlib import Path

WEAK_PREFIX: str = (
    "The evidence is weak. If the context does not clearly answer the question, "
    "say unknown. Context:"
)


@lru_cache(maxsize=1)
def _qa():
    """Load the sibling's checksum-verified local QA implementation lazily."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "automem"))
    try:
        from automem.search.recall_policy import _model_margin
    finally:
        sys.path.pop(0)
    return _model_margin


def _valid(text: str, max_bytes: int) -> bool:
    if not isinstance(text, str) or len(text) > max_bytes or not text.strip():
        return False
    try:
        return "\x00" not in text and len(text.encode("utf-8")) <= max_bytes
    except UnicodeEncodeError:
        return False


def assess_support(query: str, passages: list[str]) -> str:
    """Require a span within one passage. Never declare a partial check weak."""
    if (
        not _valid(query, 320)
        or not isinstance(passages, list)
        or not 1 <= len(passages) <= 10
        or not all(_valid(p, 16000) for p in passages)
    ):
        return "unscored"

    complete = True
    margin = _qa()
    for passage in passages:
        value = margin(query, passage, excerpt=False)
        if value is None:  # Too long for the QA model's 384-token input.
            complete = False
        elif not math.isfinite(value):
            raise RuntimeError("nonfinite reader support score")
        elif value > 0:
            return "supported"
    return "weak" if complete else "unscored"
