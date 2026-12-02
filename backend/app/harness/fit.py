"""
Purpose: Query-time fit and decision. Shows the shortlisted notes to the model, through the C5
    client, and returns the one Decision it proposes, unchanged. Never checks the proposed id
    (C6 does), never writes or edits a sender's words, never turns a failure into a none decision.
Input: checkin_text (str), intent (IntentCard), shortlist (CandidateShortlist), client
    (ModelClient), prompt_template (str); the loader takes an explicit path (Path).
Output: Decision exactly as the model returned it, a fixed none Decision for an empty shortlist
    (no model call), or AppError with component C10.
Called by: The pipeline orchestrator (C11); the Decision then goes to C6 for verification.
Calls: backend.app.contracts.contributions, backend.app.contracts.decision,
    backend.app.contracts.errors, backend.app.contracts.intent, backend.app.contracts.pipeline,
    backend.app.contracts.vocab, backend.app.models.adapter (ModelClient protocol only).
If it breaks check: docs/build_guide.md section C10 and
    .kiro/specs/c10-fit-decision/requirements.md. No clock, no environment, no database, no
    retry, no logging. Errors never carry check-in text, note text, ids, or counts.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Final

from backend.app.contracts.decision import Decision
from backend.app.contracts.errors import AppError
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.pipeline import CandidateShortlist
from backend.app.contracts.vocab import DecisionTier, ErrorCode
from backend.app.models.adapter import ModelClient

__all__ = ["COMPONENT", "EMPTY_SHORTLIST_REASON", "decide_fit", "load_fit_prompt"]

COMPONENT: Final[str] = "C10"
EMPTY_SHORTLIST_REASON: Final[str] = "No note fit this check-in."

_TASK: Final[str] = "fit_decide"
_REQUIRED_PLACEHOLDERS: Final[frozenset[str]] = frozenset(
    {"checkin_text", "intent_section", "candidates_section"}
)
_TOKEN: Final[re.Pattern[str]] = re.compile(r"\{\{|\}\}|\{(\w+)\}|[{}]")
_NO_CAPTION: Final[str] = "(no caption)"
_NOT_STATED: Final[str] = "(not stated)"


def _error(step: str, code: ErrorCode, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _empty_shortlist_decision() -> Decision:
    return Decision(
        decision=DecisionTier.NONE,
        contribution_id=None,
        reason=EMPTY_SHORTLIST_REASON,
        tone_ok=True,
    )


def _build_intent_section(intent: IntentCard) -> str:
    tones = ", ".join(tone.value for tone in intent.tone_wanted) or _NOT_STATED
    feelings = ", ".join(intent.feeling) or _NOT_STATED
    lines = [
        f"preference: {intent.preference.value}",
        f"tone wanted: {tones}",
        f"feeling: {feelings}",
        f"event: {intent.event if intent.event is not None else _NOT_STATED}",
        "person requested: "
        f"{intent.person_requested if intent.person_requested is not None else _NOT_STATED}",
    ]
    return "\n".join(lines)


def _build_candidates_section(shortlist: CandidateShortlist) -> str:
    blocks: list[str] = []
    for candidate in shortlist.candidates:
        caption = candidate.caption if candidate.caption is not None else _NO_CAPTION
        blocks.append(
            "\n".join(
                [
                    "=== CANDIDATE ===",
                    f"id: {candidate.id}",
                    f"type: {candidate.type.value}",
                    f"caption: {caption}",
                    "text:",
                    candidate.text,
                    "=== END CANDIDATE ===",
                ]
            )
        )
    return "\n".join(blocks)


def _render_prompt(
    checkin_text: str,
    intent: IntentCard,
    shortlist: CandidateShortlist,
    prompt_template: str,
) -> str:
    values = {
        "checkin_text": checkin_text,
        "intent_section": _build_intent_section(intent),
        "candidates_section": _build_candidates_section(shortlist),
    }
    seen: set[str] = set()

    def substitute(match: re.Match[str]) -> str:
        token = match.group(0)
        if token == "{{":
            return "{"
        if token == "}}":
            return "}"
        name = match.group(1)
        if name is None or name not in values:
            raise _error(
                "render_prompt",
                ErrorCode.VALIDATION_ERROR,
                "the prompt template has an unknown placeholder or an unescaped brace",
            )
        seen.add(name)
        return values[name]

    rendered = _TOKEN.sub(substitute, prompt_template)
    if seen != _REQUIRED_PLACEHOLDERS:
        raise _error(
            "render_prompt",
            ErrorCode.VALIDATION_ERROR,
            "the prompt template lacks a required placeholder",
        )
    return rendered


def load_fit_prompt(path: Path) -> str:
    """Read the fit prompt template from an explicit path.

    IN: path (Path) of the template file; there is no default path.
    OUT: str, the file text exactly as stored (no stripping, no substitution).
    FAILS-WITH: AppError with component C10, step load_prompt, code CONFIG_MISSING when the file
        does not exist, cannot be read, or is not valid UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _error(
            "load_prompt",
            ErrorCode.CONFIG_MISSING,
            f"the fit prompt template could not be read ({type(exc).__name__})",
        ) from exc


async def decide_fit(
    checkin_text: str,
    intent: IntentCard,
    shortlist: CandidateShortlist,
    client: ModelClient,
    prompt_template: str,
) -> Decision:
    """Ask the model to choose one shortlisted note for a check-in, or none.

    IN: checkin_text (non-blank str without NUL), intent (IntentCard with crisis_flag False),
        shortlist (CandidateShortlist), client (ModelClient with an async generate method),
        prompt_template (non-blank str with the placeholders {checkin_text}, {intent_section},
        {candidates_section}).
    OUT: the Decision the model returned, unchanged; a fixed none Decision without a model call
        when the shortlist is empty. The model is called once; there is no retry. The proposed
        contribution_id is not checked here; C6 verifies it.
    FAILS-WITH: AppError with component C10, code VALIDATION_ERROR, retryable False at step
        validate_checkin_text, validate_intent, validate_shortlist, validate_client,
        validate_prompt_template, or render_prompt; code MODEL_INVALID_OUTPUT, retryable False
        at step verify_result_type; an AppError raised by the client propagates unchanged.
    """
    # Input validation happens first, before the empty-shortlist branch, rendering, or the model call
    if not isinstance(checkin_text, str) or checkin_text.strip() == "" or "\x00" in checkin_text:
        raise _error(
            "validate_checkin_text",
            ErrorCode.VALIDATION_ERROR,
            "checkin_text must be a non-blank string without a NUL character",
        )
    if not isinstance(intent, IntentCard):
        raise _error(
            "validate_intent",
            ErrorCode.VALIDATION_ERROR,
            f"intent must be an IntentCard, got {type(intent).__name__}",
        )
    if intent.crisis_flag is True:
        raise _error(
            "validate_intent",
            ErrorCode.VALIDATION_ERROR,
            "a crisis intent must be handled before the fit step",
        )
    if not isinstance(shortlist, CandidateShortlist):
        raise _error(
            "validate_shortlist",
            ErrorCode.VALIDATION_ERROR,
            f"shortlist must be a CandidateShortlist, got {type(shortlist).__name__}",
        )
    if not inspect.iscoroutinefunction(getattr(client, "generate", None)):
        raise _error(
            "validate_client",
            ErrorCode.VALIDATION_ERROR,
            "client must provide an awaitable generate method",
        )
    if not isinstance(prompt_template, str) or prompt_template.strip() == "":
        raise _error(
            "validate_prompt_template",
            ErrorCode.VALIDATION_ERROR,
            "prompt_template must be a non-blank string",
        )

    if not shortlist.candidates:
        return _empty_shortlist_decision()

    prompt = _render_prompt(checkin_text, intent, shortlist, prompt_template)
    result = await client.generate(task=_TASK, prompt=prompt, response_model=Decision)

    if not isinstance(result, Decision):
        raise _error(
            "verify_result_type",
            ErrorCode.MODEL_INVALID_OUTPUT,
            f"the model reply must be a Decision, got {type(result).__name__}",
        )
    return result
