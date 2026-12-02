"""
Purpose: Load the C18 direct-choice prompt file and render it for one check-in and candidate list.
Input: The prompt template file backend/app/prompts/c18_direct_choice.md, a check-in text, and the
    eligible candidate notes.
Output: The template text, or the rendered prompt string.
Called by: evals/run_eval.py, evals/baselines/direct_model.py.
Calls: backend.app.contracts (AppError, Contribution, ErrorCode), the standard library.
If it breaks check: backend/app/prompts/c18_direct_choice.md. The prompt carries the check-in text and
    the candidate id, text and caption only. It never carries answer lists or scorer results.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

__all__ = ["COMPONENT", "load_prompt", "render_prompt"]

COMPONENT: Final[str] = "C18"

_PROMPT_FILE: Final[Path] = (
    Path(__file__).resolve().parents[2] / "backend" / "app" / "prompts" / "c18_direct_choice.md"
)


def _error(step: str, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=message_dev,
        retryable=False,
    )


def load_prompt() -> str:
    """Read the direct-choice prompt template.

    IN: nothing.
    OUT: the template text, with {checkin_text} and {candidates_section} placeholders.
    FAILS-WITH: AppError with component C18 and step load_prompt if the file cannot be read or is blank.
    """
    try:
        text = _PROMPT_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise _error("load_prompt", "the direct-choice prompt file cannot be read") from exc
    if text.strip() == "":
        raise _error("load_prompt", "the direct-choice prompt file is blank")
    return text


def render_prompt(template: str, check_in: str, candidates: Sequence[Contribution]) -> str:
    """Fill the template with the check-in and the candidate notes.

    IN: template (str from load_prompt), check_in (non-empty str), candidates (Sequence of Contribution).
    OUT: the prompt string. Each candidate shows its id, text, and caption when it has one.
    FAILS-WITH: AppError with component C18 and step render_prompt for a bad template or check_in.
    """
    if not isinstance(template, str) or "{checkin_text}" not in template:
        raise _error("render_prompt", "template must be a str with a {checkin_text} placeholder")
    if not isinstance(check_in, str) or check_in == "":
        raise _error("render_prompt", "check_in must be a non-empty string")
    lines: list[str] = []
    for candidate in candidates:
        lines.append(f"[{candidate.id}] {candidate.text}")
        if candidate.caption is not None:
            lines.append(f"    caption: {candidate.caption}")
    return template.format(checkin_text=check_in, candidates_section="\n".join(lines))