"""
Purpose: Similarity baseline for the C18 eval. Ranks the eligible notes by cosine similarity to the
    check-in text and picks the top one, or none when no note shares anything with the check-in.
Input: check_in (str), candidates (Sequence[Contribution], already C2-eligible), embedder
    (Callable[[str], list[float]], injected).
Output: The id of the best-ranked candidate, or None.
Called by: evals/run_eval.py.
Calls: backend.app.contracts (AppError, Contribution, ErrorCode), the standard library.
If it breaks check: .kiro/specs/eval-harness-c18/requirements.md Requirement 4. Ties go to the
    earlier candidate. No model SDK is imported here and no note is chosen from outside `candidates`.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Callable, Sequence
from typing import Final

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

__all__ = ["COMPONENT", "choose", "hashed_embedder"]

COMPONENT: Final[str] = "C18"

_DIMENSIONS: Final[int] = 256
_TOKEN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9']+")


def _error(step: str, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=message_dev,
        retryable=False,
    )


def hashed_embedder(text: str) -> list[float]:
    """Embed text as a hashed term-frequency vector. Deterministic and offline.

    IN: text (str).
    OUT: list of 256 floats; each token adds 1.0 to the bucket picked by its SHA-256 prefix.
    FAILS-WITH: AppError with component C18 and step similarity_embed if text is not a str.
    """
    if not isinstance(text, str):
        raise _error("similarity_embed", "text to embed must be a str")
    vector = [0.0] * _DIMENSIONS
    for token in _TOKEN.findall(text.lower()):
        bucket = int.from_bytes(hashlib.sha256(token.encode("utf-8")).digest()[:4], "big")
        vector[bucket % _DIMENSIONS] += 1.0
    return vector


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norm if norm > 0.0 else 0.0


def _candidate_text(candidate: Contribution) -> str:
    return candidate.text if candidate.caption is None else f"{candidate.text} {candidate.caption}"


async def choose(
    *,
    check_in: str,
    candidates: Sequence[Contribution],
    embedder: Callable[[str], list[float]],
) -> str | None:
    """Choose the candidate most similar to the check-in.

    IN: check_in (non-empty str), candidates (Sequence of Contribution, already eligible),
        embedder (callable from text to a vector).
    OUT: the id of the highest-scoring candidate (first in list order on a tie), or None when
        there are no candidates or the best score is not above zero.
    FAILS-WITH: AppError with component C18 and step validate_arguments for a bad argument;
        step similarity_embed if the embedder fails or returns vectors of different lengths.
    """
    if not isinstance(check_in, str) or check_in == "":
        raise _error("validate_arguments", "check_in must be a non-empty string")
    if not all(isinstance(c, Contribution) for c in candidates):
        raise _error("validate_arguments", "candidates must hold only Contribution objects")
    if not callable(embedder):
        raise _error("validate_arguments", "embedder must be callable")
    if len(candidates) == 0:
        return None
    try:
        query = embedder(check_in)
        scores = [_cosine(query, embedder(_candidate_text(c))) for c in candidates]
    except Exception as exc:
        raise _error("similarity_embed", f"embedding failed with {type(exc).__name__}") from exc
    best = max(range(len(scores)), key=lambda i: (scores[i], -i))
    if scores[best] <= 0.0:
        return None
    return candidates[best].id