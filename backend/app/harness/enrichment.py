"""
Purpose: Write-time enrichment. Asks the model, through the C5 client, for the private index card of one
    contribution and returns the validated IndexCard. The card never replaces the sender's words.
Input: contribution (Contribution), client (ModelClient), prompt_template (str); the loader takes an
    explicit path (Path).
Output: IndexCard whose contribution_id matches the contribution and whose reveal_safe is the model
    value AND the contribution value; or AppError with component C7.
Called by: The API write path (C12), seed tooling (C14); results are stored by C4.
Calls: backend.app.contracts.contributions, backend.app.contracts.errors, backend.app.contracts.vocab,
    backend.app.models.adapter (ModelClient protocol only).
If it breaks check: docs/build_guide.md section C7 and .kiro/specs/c7-index-card-writer/requirements.md.
    No clock, no environment, no database, no retry. Errors and logs never carry private content.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Final

from backend.app.contracts.contributions import Contribution, IndexCard
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.models.adapter import ModelClient

__all__ = ["COMPONENT", "load_index_card_prompt", "write_index_card"]

COMPONENT: Final[str] = "C7"

_TASK: Final[str] = "index_card"
_REQUIRED_PLACEHOLDERS: Final[frozenset[str]] = frozenset({"id", "type", "text", "caption"})
_TOKEN: Final[re.Pattern[str]] = re.compile(r"\{\{|\}\}|\{(\w+)\}|[{}]")


def _error(step: str, code: ErrorCode, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _render_prompt(contribution: Contribution, prompt_template: str) -> str:
    values = {
        "id": contribution.id,
        "type": contribution.type.value,
        "text": contribution.text,
        "caption": contribution.caption if contribution.caption is not None else "",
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


def load_index_card_prompt(path: Path) -> str:
    """Read the index-card prompt template from an explicit path.

    IN: path (Path) of the template file; there is no default path.
    OUT: str, the file text exactly as stored (no stripping, no substitution).
    FAILS-WITH: AppError with component C7, step load_prompt, code CONFIG_MISSING when the file does
        not exist, cannot be read, or is not valid UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _error(
            "load_prompt",
            ErrorCode.CONFIG_MISSING,
            f"the index-card prompt template could not be read ({type(exc).__name__})",
        ) from exc


async def write_index_card(
    contribution: Contribution,
    client: ModelClient,
    prompt_template: str,
) -> IndexCard:
    """Ask the model for the private index card of one contribution and verify it.

    IN: contribution (Contribution), client (ModelClient with an async generate method),
        prompt_template (non-blank str with the placeholders {id}, {type}, {text}, {caption}).
    OUT: IndexCard with contribution_id equal to contribution.id and reveal_safe equal to the model
        value AND contribution.reveal_safe. The model is called once; there is no retry.
    FAILS-WITH: AppError with component C7, code VALIDATION_ERROR, retryable False at step
        validate_contribution, validate_client, validate_prompt_template, or render_prompt;
        code MODEL_INVALID_OUTPUT at step verify_card_type when the reply is not an IndexCard and at
        step verify_card_identity (retryable False) when its contribution_id differs; an AppError
        raised by the client propagates unchanged.
    """
    # Input validation happens first, before the prompt is rendered or the model is called
    if not isinstance(contribution, Contribution):
        raise _error(
            "validate_contribution",
            ErrorCode.VALIDATION_ERROR,
            f"contribution must be a Contribution, got {type(contribution).__name__}",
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

    prompt = _render_prompt(contribution, prompt_template)
    card = await client.generate(task=_TASK, prompt=prompt, response_model=IndexCard)

    if not isinstance(card, IndexCard):
        raise _error(
            "verify_card_type",
            ErrorCode.MODEL_INVALID_OUTPUT,
            f"the model reply must be an IndexCard, got {type(card).__name__}",
        )
    if card.contribution_id != contribution.id:
        raise _error(
            "verify_card_identity",
            ErrorCode.MODEL_INVALID_OUTPUT,
            "the card contribution_id differs from the submitted contribution id",
        )

    if card.reveal_safe and not contribution.reveal_safe:
        return IndexCard.model_validate({**card.model_dump(), "reveal_safe": False})
    return card
