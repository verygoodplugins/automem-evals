"""Conservative two-draft selection over a single shared reader context."""

import math
from collections.abc import Sequence

from answer_verification import verify_answer
from local_reader import abstains, normalized

# Fixed experimental thresholds in expected token F1 units, not probabilities.
MIN_SUPPORT = 0.50
MIN_GAIN = 0.20


def rerank(query: str, drafts: Sequence[str], passages: list[str]) -> int:
    """Return the original index. An abstention on either side keeps draft zero."""
    if isinstance(drafts, str) or len(drafts) != 2:
        raise ValueError("two answer drafts required")
    if any(not isinstance(d, str) or not normalized(d) or abstains(d) for d in drafts):
        return 0
    if normalized(drafts[0]) == normalized(drafts[1]):
        return 0

    scores = []
    for draft in drafts:
        result = verify_answer(query, draft, passages)
        if result is None or not 0 <= result[0] <= 1:
            return 0
        scores.append(result[0])

    incumbent, challenger = scores
    gain = challenger - incumbent
    # Treat a representational rounding difference at exactly 0.20 as a tie
    # with the required gain. Equal draft scores always retain the incumbent.
    clears_margin = gain >= MIN_GAIN or math.isclose(
        gain, MIN_GAIN, rel_tol=0, abs_tol=1e-12
    )
    return int(challenger >= MIN_SUPPORT and clears_margin)
