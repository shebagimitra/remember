"""
Purpose: Query-time intent reading and scene direction. Asks the model, through the C5 client, for one
    IntentAndDirection for a recipient check-in and verifies it against the scene manifest and the
    supplied people before returning it unchanged. Never repairs, defaults, or rewrites a value.
Input: checkin_text (str), people (list[Person] | None), manifest (SceneManifest), client
    (ModelClient), prompt_template (str); the loader takes an explicit path (Path).
Output: IntentAndDirection exactly as the model returned it, or AppError with component C8.
Called by: The pipeline orchestrator (C11); crisis_flag, preference, and topic_label go on to C6 and C9.
Calls: backend.app.contracts.errors, backend.app.contracts.intent, backend.app.contracts.people,
    backend.app.contracts.scenes, backend.app.contracts.vocab, backend.app.models.adapter
    (ModelClient protocol only).
If it breaks check: docs/build_guide.md section C8 and
    .kiro/specs/c8-intent-reader-scene-director/requirements.md. No clock, no environment, no
    database, no retry. Errors and logs never carry the check-in text or a person name.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.intent import IntentAndDirection, RevealDirection
from backend.app.contracts.people import Person
from backend.app.contracts.scenes import SceneEntry, SceneManifest
from backend.app.contracts.vocab import ErrorCode
from backend.app.models.adapter import ModelClient

__all__ = ["COMPONENT", "load_intent_prompt", "read_intent"]

COMPONENT: Final[str] = "C8"

_TASK: Final[str] = "intent_direction"
_REQUIRED_PLACEHOLDERS: Final[frozenset[str]] = frozenset({"checkin_text", "people_section", "scene_menu"})
_TOKEN: Final[re.Pattern[str]] = re.compile(r"\{\{|\}\}|\{(\w+)\}|[{}]")
_NON_ALNUM: Final[re.Pattern[str]] = re.compile(r"[\W_]+")
_TOPIC_LABEL_MAX_WORDS: Final[int] = 4
_TOPIC_LABEL_MAX_CHARS: Final[int] = 40
_RAW_ECHO_MIN_WORD_RUN: Final[int] = 3


def _error(step: str, code: ErrorCode, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _build_people_section(people: list[Person] | None) -> str:
    if not people:
        return ""
    lines = ["People the recipient may ask for (copy a name exactly as written):"]
    lines.extend(f"- {person.name}" for person in people)
    return "\n".join(lines)


def _build_scene_menu(manifest: SceneManifest) -> str:
    lines: list[str] = []
    for entry in manifest.scenes:
        palettes = ", ".join(palette.value for palette in entry.palettes)
        lines.append(f"scene: {entry.id.value}")
        lines.append(f"  palettes: {palettes}")
        lines.extend(f"  caption {index}: {caption}" for index, caption in enumerate(entry.captions))
    return "\n".join(lines)


def _render_prompt(
    checkin_text: str,
    people: list[Person] | None,
    manifest: SceneManifest,
    prompt_template: str,
) -> str:
    values = {
        "checkin_text": checkin_text,
        "people_section": _build_people_section(people),
        "scene_menu": _build_scene_menu(manifest),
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


def _scene_entry(direction: RevealDirection, manifest: SceneManifest) -> SceneEntry:
    for entry in manifest.scenes:
        if entry.id == direction.scene:
            return entry
    raise _error(
        "verify_direction_scene",
        ErrorCode.MODEL_INVALID_OUTPUT,
        "the chosen scene has no entry in the scene manifest",
    )


def _verify_direction(direction: RevealDirection, manifest: SceneManifest) -> None:
    entry = _scene_entry(direction, manifest)
    if direction.palette not in entry.palettes:
        raise _error(
            "verify_direction_palette",
            ErrorCode.MODEL_INVALID_OUTPUT,
            "the chosen palette is not offered by the chosen scene",
        )
    caption_id = direction.caption_id
    if (
        not isinstance(caption_id, int)
        or isinstance(caption_id, bool)
        or not 0 <= caption_id < len(entry.captions)
    ):
        raise _error(
            "verify_direction_caption",
            ErrorCode.MODEL_INVALID_OUTPUT,
            "the caption_id is not a valid index into the chosen scene captions",
        )


def _words(text: str) -> list[str]:
    return _NON_ALNUM.sub(" ", text.casefold()).split()


def _is_raw_checkin_echo(topic_label: str, checkin_text: str) -> bool:
    label_words = _words(topic_label)
    checkin_words = _words(checkin_text)
    if label_words == checkin_words:
        return True
    size = _RAW_ECHO_MIN_WORD_RUN
    checkin_runs = {
        tuple(checkin_words[i : i + size]) for i in range(len(checkin_words) - size + 1)
    }
    return any(
        tuple(label_words[i : i + size]) in checkin_runs
        for i in range(len(label_words) - size + 1)
    )


def _verify_topic_label(topic_label: str, checkin_text: str) -> None:
    if (
        len(topic_label.split()) > _TOPIC_LABEL_MAX_WORDS
        or len(topic_label) > _TOPIC_LABEL_MAX_CHARS
        or _is_raw_checkin_echo(topic_label, checkin_text)
    ):
        raise _error(
            "verify_topic_label",
            ErrorCode.MODEL_INVALID_OUTPUT,
            "the topic_label is too long or repeats the check-in",
        )


def _verify_person_requested(person_requested: str | None, people: list[Person] | None) -> None:
    if person_requested is None:
        return
    if people is None or all(person.name != person_requested for person in people):
        raise _error(
            "verify_person_requested",
            ErrorCode.MODEL_INVALID_OUTPUT,
            "person_requested does not match a supplied person",
        )


def load_intent_prompt(path: Path) -> str:
    """Read the intent prompt template from an explicit path.

    IN: path (Path) of the template file; there is no default path.
    OUT: str, the file text exactly as stored (no stripping, no substitution).
    FAILS-WITH: AppError with component C8, step load_prompt, code CONFIG_MISSING when the file does
        not exist, cannot be read, or is not valid UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise _error(
            "load_prompt",
            ErrorCode.CONFIG_MISSING,
            f"the intent prompt template could not be read ({type(exc).__name__})",
        ) from exc


async def read_intent(
    checkin_text: str,
    people: list[Person] | None,
    manifest: SceneManifest,
    client: ModelClient,
    prompt_template: str,
) -> IntentAndDirection:
    """Ask the model for the intent and scene direction of one check-in and verify the reply.

    IN: checkin_text (non-blank str without NUL), people (list[Person] or None), manifest
        (SceneManifest), client (ModelClient with an async generate method), prompt_template
        (non-blank str with the placeholders {checkin_text}, {people_section}, {scene_menu}).
    OUT: the IntentAndDirection the model returned, unchanged. The model is called once; there is
        no retry.
    FAILS-WITH: AppError with component C8, code VALIDATION_ERROR, retryable False at step
        validate_checkin_text, validate_people, validate_manifest, validate_client,
        validate_prompt_template, or render_prompt; code MODEL_INVALID_OUTPUT, retryable False at
        step verify_result_type, verify_direction_scene, verify_direction_palette,
        verify_direction_caption, verify_topic_label, or verify_person_requested; an AppError
        raised by the client propagates unchanged.
    """
    # Input validation happens first, before the prompt is rendered or the model is called
    if not isinstance(checkin_text, str) or checkin_text.strip() == "" or "\x00" in checkin_text:
        raise _error(
            "validate_checkin_text",
            ErrorCode.VALIDATION_ERROR,
            "checkin_text must be a non-blank string without a NUL character",
        )
    if people is not None and (
        not isinstance(people, list) or not all(isinstance(person, Person) for person in people)
    ):
        raise _error(
            "validate_people",
            ErrorCode.VALIDATION_ERROR,
            "people must be None or a list of Person",
        )
    if not isinstance(manifest, SceneManifest):
        raise _error(
            "validate_manifest",
            ErrorCode.VALIDATION_ERROR,
            f"manifest must be a SceneManifest, got {type(manifest).__name__}",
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

    prompt = _render_prompt(checkin_text, people, manifest, prompt_template)
    result = await client.generate(
        task=_TASK, prompt=prompt, response_model=IntentAndDirection
    )

    if not isinstance(result, IntentAndDirection):
        raise _error(
            "verify_result_type",
            ErrorCode.MODEL_INVALID_OUTPUT,
            f"the model reply must be an IntentAndDirection, got {type(result).__name__}",
        )
    _verify_direction(result.direction, manifest)
    _verify_topic_label(result.intent.topic_label, checkin_text)
    _verify_person_requested(result.intent.person_requested, people)
    return result
