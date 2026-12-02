"""
Purpose: Load seed/seed.json into validated C1 contracts, build the seed.db template through C4,
    and provide the demo reset and clock helpers. The seed notes are verbatim human words.
Input: seed_json_path and seed_db_path (Path, always passed in); for the helpers, a SandboxManager
    or SandboxRepository, a session id, and an injected aware `now` or a timedelta.
Output: SeedData (validated contracts), a written seed.db, a reset sandbox, or an advanced ClockState.
Called by: The API layer startup (C12) and the demo shell.
Calls: backend.app.contracts.*, backend.app.db (build_seed_db, SandboxManager, SandboxRepository),
    backend.app.clock (advance_clock, require_aware_now), backend.app.error_helpers.
If it breaks check: .kiro/steering/failure_map.md (C14 row). Every note text is pinned by SHA-256 in
    EXPECTED_TEXT_SHA256; a mismatch means seed/seed.json drifted from docs/blueprint.md section 9.
    No note text, index card, or clock value is ever logged.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final, TypeVar

from pydantic import ValidationError

from backend.app.clock import advance_clock, require_aware_now
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import ChipDefinition, ClockState
from backend.app.contracts.people import Person, Relationship
from backend.app.contracts.vocab import (
    AccessoryId,
    EmotionalJob,
    GhostMoodId,
    IntentPreference,
    PaletteId,
    SpeedId,
    Tone,
)
from backend.app.db import SandboxManager, SandboxRepository, build_seed_db
from backend.app.error_helpers import config_missing_error, validation_error

__all__ = [
    "COMPONENT",
    "EXPECTED_CHIP_IDS",
    "EXPECTED_TEXT_SHA256",
    "SeedData",
    "SeedEvent",
    "advance_demo_clock",
    "build_seed_template",
    "load_seed",
    "reset_demo",
]

COMPONENT: Final[str] = "C14"

# SHA-256 of each seed note text (UTF-8), taken from docs/blueprint.md section 9.
EXPECTED_TEXT_SHA256: Final[Mapping[str, str]] = {
    "S1": "2b7c9a5b663e2f8c8cf285232da51de42ed2b3c1b35eedb66c66943605f6fd9f",
    "S2": "2fd3bd38b34993d27db28df4185158be162ea9dc5580e6a15d10523213a0c143",
    "S3": "547b1b4eb0d7df22dc17e811e7c039eb7a2a31dcb1c558277bddcf6a5227a067",
    "S4": "64df18e5a6ef7bc20db92999e6fd025e0ed78bd2b7c54bac5852774a8d6b4539",
    "S5": "f8dab6f152d0be6e66287cdb4aab9e81d0afc71afe355dc123fc933d1513adf9",
    "S6": "c3440e64edbfaf53f5299ef1053bca39b81a4f6db551afb55794eb68368932f1",
    "S7": "c7320373b4c618273251b391a53d3be607e9ad6a5f2be9f3f89333d18ca46bae",
    "S8": "841b340f362f54a91030a8c1349957ed182ecf3677e883ef4252589eff1e65ee",
    "S9": "64f0ff5802127696dd06a4cfc6aa14a0cbfca84faa647b0e30ca63620f2c1d29",
    "S10": "5579b806a80028e0fddbb0a50392198938a2c8006fce96cd3dca5d7a5fd47572",
    "S11": "e37082c276860c531189c35434787db34b209a14411b8e508e8e9db79f613964",
    "S12": "44663787ed8d991b0014b0f1bf33346f10d243a43cd16b7c59593c0f482a9cdc",
    "S13": "8f77499e9b55534c41ffdb99c9032b50ac93f2e895933b12944cd8638b31711c",
    "J1": "f806fb69f537434304e321e5b2d5ca6ba58e987d51176716dc0084eafba109f3",
    "J2": "885a6018c399a0666d3c3380851166ad8349c3b7c0507d044ab31db11ee7284d",
    "J3": "e56b69ee3eb15d367a77ff5787128cf25f30c8ab60fafcbd98c6e3d54cf26e8d",
    "J4": "a7bdd680522b6c8d1ee0bcb39c5a97f3843e5272e566752e593b80ab98ae2a0f",
    "J5": "d98fc751e0bc355a6eb29f23a340e59d2a530ee0dcd500326678e3c4338b66db",
    "P1": "1514f684f3e8f4d9723f6b8e49a16771d422cd360b75bdf26da06b6599de48c2",
    "P2": "e84b420622db56db08b8564d20a4186bf8a2b11ab70b1dce7b3544167d6689d3",
}

EXPECTED_CHIP_IDS: Final[tuple[str, ...]] = (
    "chip_funny",
    "chip_thinking",
    "chip_memory",
    "chip_admire",
    "chip_proud",
    "chip_rough_day",
    "chip_self_doubt",
)

_TOP_LEVEL_KEYS: Final[frozenset[str]] = frozenset(
    {"demo_start_date", "people", "relationships", "events", "chips", "contributions"}
)
_CHIP_KEYS: Final[frozenset[str]] = frozenset({"id", "label", "emotional_job", "default_scene"})
_EVENT_KEYS: Final[frozenset[str]] = frozenset({"id", "recipient_id", "title", "scheduled_at"})
_FORBIDDEN_SENDER_NAME: Final[str] = "james"
_J5_ID: Final[str] = "J5"

# Pre-written chip intent per emotional job: (preference, tones, palette, speed, accessory, mood).
_ChipPreset = tuple[IntentPreference, tuple[Tone, ...], PaletteId, SpeedId, AccessoryId, GhostMoodId]
_CHIP_PRESETS: Final[Mapping[EmotionalJob, _ChipPreset]] = {
    EmotionalJob.HUMOR: (
        IntentPreference.DISTRACTION, (Tone.PLAYFUL,),
        PaletteId.BRIGHT, SpeedId.LIVELY, AccessoryId.PARTY_HAT, GhostMoodId.CHEEKY,
    ),
    EmotionalJob.THINKING_OF_YOU: (
        IntentPreference.COMFORT, (Tone.WARM, Tone.TENDER),
        PaletteId.WARM, SpeedId.SLOW, AccessoryId.NONE, GhostMoodId.SHY,
    ),
    EmotionalJob.SHARED_MEMORY: (
        IntentPreference.COMFORT, (Tone.WARM,),
        PaletteId.WARM, SpeedId.SLOW, AccessoryId.SCARF, GhostMoodId.SLEEPY,
    ),
    EmotionalJob.ADMIRATION: (
        IntentPreference.CELEBRATE, (Tone.WARM,),
        PaletteId.BRIGHT, SpeedId.NORMAL, AccessoryId.NONE, GhostMoodId.CHEERFUL,
    ),
    EmotionalJob.PRIDE: (
        IntentPreference.CELEBRATE, (Tone.WARM,),
        PaletteId.BRIGHT, SpeedId.NORMAL, AccessoryId.TINY_CAPE, GhostMoodId.CHEERFUL,
    ),
    EmotionalJob.COMFORT: (
        IntentPreference.COMFORT, (Tone.GENTLE, Tone.WARM),
        PaletteId.WARM, SpeedId.SLOW, AccessoryId.SCARF, GhostMoodId.SLEEPY,
    ),
    EmotionalJob.SELF_BELIEF: (
        IntentPreference.COMFORT, (Tone.DIRECT, Tone.WARM),
        PaletteId.COOL, SpeedId.SLOW, AccessoryId.TINY_CAPE, GhostMoodId.SHY,
    ),
}  # fmt: skip


@dataclass(frozen=True)
class SeedEvent:
    """A scheduled event a contribution can be attached to. Not stored in seed.db."""

    id: str
    recipient_id: str
    title: str
    scheduled_at: datetime


@dataclass(frozen=True)
class SeedData:
    """Everything parsed and validated from seed.json. Immutable tuples only."""

    initial_now: datetime
    people: tuple[Person, ...]
    relationships: tuple[Relationship, ...]
    events: tuple[SeedEvent, ...]
    chips: tuple[ChipDefinition, ...]
    contributions: tuple[Contribution, ...]


def _fail(step: str, message: str) -> AppError:
    return validation_error(COMPONENT, step, message)


def _as_list(step: str, name: str, value: object) -> list[Any]:
    if not isinstance(value, list):
        raise _fail(step, f"{name} must be a list")
    return value


def _as_dict(step: str, name: str, value: object, keys: frozenset[str] | None = None) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise _fail(step, f"{name} must be an object")
    if keys is not None and set(value) != keys:
        raise _fail(step, f"{name} has missing or unknown keys")
    return value


def _as_aware_datetime(step: str, name: str, value: object) -> datetime:
    if not isinstance(value, str):
        raise _fail(step, f"{name} must be an ISO 8601 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise _fail(step, f"{name} is not a valid ISO 8601 datetime") from None
    return require_aware_now(parsed, component=COMPONENT, step=step)


def _read_json(seed_json_path: object) -> dict[str, Any]:
    step = "read_seed"
    if not isinstance(seed_json_path, Path):
        raise _fail(step, "seed_json_path must be a Path")
    if not seed_json_path.is_file():
        raise config_missing_error(COMPONENT, step, "seed.json not found")
    try:
        raw = json.loads(seed_json_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise _fail(step, "seed.json could not be read as UTF-8 JSON") from None
    return _as_dict(step, "seed.json", raw, _TOP_LEVEL_KEYS)


_M = TypeVar("_M", Person, Relationship, Contribution)


def _parse_models(step: str, name: str, model: type[_M], items: list[Any]) -> tuple[_M, ...]:
    parsed: list[_M] = []
    for index, item in enumerate(items):
        try:
            parsed.append(model.model_validate(item))
        except ValidationError:
            raise _fail(step, f"{name}[{index}] failed contract validation") from None
    return tuple(parsed)


def _parse_events(raw: list[Any]) -> tuple[SeedEvent, ...]:
    step = "parse_events"
    events: list[SeedEvent] = []
    for index, item in enumerate(raw):
        data = _as_dict(step, f"events[{index}]", item, _EVENT_KEYS)
        if not all(isinstance(data[k], str) and data[k] for k in ("id", "recipient_id", "title")):
            raise _fail(step, f"events[{index}] has an invalid id, recipient_id or title")
        events.append(
            SeedEvent(
                id=data["id"],
                recipient_id=data["recipient_id"],
                title=data["title"],
                scheduled_at=_as_aware_datetime(step, f"events[{index}].scheduled_at", data["scheduled_at"]),
            )
        )
    if len({e.id for e in events}) != len(events):
        raise _fail(step, "duplicate event id")
    return tuple(events)


def _parse_chips(raw: list[Any]) -> tuple[ChipDefinition, ...]:
    step = "parse_chips"
    chips: list[ChipDefinition] = []
    for index, item in enumerate(raw):
        data = _as_dict(step, f"chips[{index}]", item, _CHIP_KEYS)
        try:
            job = EmotionalJob(data["emotional_job"])
        except ValueError:
            raise _fail(step, f"chips[{index}] has an unknown emotional_job") from None
        preset = _CHIP_PRESETS.get(job)
        if preset is None:
            raise _fail(step, f"chips[{index}] has an emotional_job with no preset")
        preference, tones, palette, speed, accessory, mood = preset
        try:
            chips.append(
                ChipDefinition.model_validate(
                    {
                        **data,
                        "preset_intent": {
                            "intent": {
                                "feeling": [data["label"]],
                                "event": None,
                                "tone_wanted": list(tones),
                                "person_mentioned": None,
                                "person_requested": None,
                                "preference": preference,
                                "crisis_flag": False,
                                "topic_label": data["label"],
                            },
                            "direction": {
                                "scene": data["default_scene"],
                                "palette": palette,
                                "speed": speed,
                                "accessory": accessory,
                                "ghost_mood": mood,
                                "caption_id": 0,
                            },
                        },
                    }
                )
            )
        except ValidationError:
            raise _fail(step, f"chips[{index}] failed contract validation") from None
    if tuple(c.id for c in chips) != EXPECTED_CHIP_IDS:
        raise _fail(step, "chips must be exactly the fixed menu, in order")
    return tuple(chips)


def _check_contributions(
    people: tuple[Person, ...],
    relationships: tuple[Relationship, ...],
    events: tuple[SeedEvent, ...],
    contributions: tuple[Contribution, ...],
) -> None:
    step = "check_contributions"
    if {c.id for c in contributions} != set(EXPECTED_TEXT_SHA256) or len(contributions) != len(
        EXPECTED_TEXT_SHA256
    ):
        raise _fail(step, "contribution ids must be exactly S1-S13, J1-J5, P1-P2")
    event_by_id = {e.id: e for e in events}
    for c in contributions:
        digest = hashlib.sha256(c.text.encode("utf-8")).hexdigest()
        if digest != EXPECTED_TEXT_SHA256[c.id]:
            raise _fail(step, f"text of {c.id} does not match the blueprint hash")
        card = c.index_card
        if card is None or card.contribution_id != c.id or card.reveal_safe != c.reveal_safe:
            raise _fail(step, f"{c.id} needs an index card that matches its id and reveal_safe")
        if c.event_id is not None:
            event = event_by_id.get(c.event_id)
            if event is None or event.recipient_id != c.recipient_id:
                raise _fail(step, f"{c.id} references an unknown event or the wrong recipient")
    j5 = next(c for c in contributions if c.id == _J5_ID)
    if j5.type != "voice" or j5.media_path is None or Path(j5.media_path).is_absolute():
        raise _fail(step, "J5 must be a voice contribution with a relative media_path")
    if j5.index_card is None or j5.index_card.media_text is None:
        raise _fail(step, "J5 index card needs media_text")
    if EmotionalJob.THINKING_OF_YOU not in j5.index_card.emotional_jobs:
        raise _fail(step, "J5 index card must include thinking_of_you")
    people_by_id = {p.id: p for p in people}
    barred = {p.id for p in people if p.name.casefold() == _FORBIDDEN_SENDER_NAME}
    if barred & {c.sender_id for c in contributions} or barred & {r.sender_id for r in relationships}:
        raise _fail(step, "the cameo character must not be a sender")
    senders = {c.sender_id for c in contributions}
    if not senders <= people_by_id.keys():
        raise _fail(step, "a contribution references an unknown sender")


def load_seed(seed_json_path: Path) -> SeedData:
    """Parse and fully validate seed.json without touching the database.

    IN: seed_json_path (Path to seed.json; no default).
    OUT: SeedData of frozen C1 contracts, with text verbatim.
    FAILS-WITH: AppError (C14) CONFIG_MISSING at read_seed if the file is absent; VALIDATION_ERROR at
        read_seed, parse_*, or check_contributions on bad JSON, a contract violation, drifted note text,
        a missing or mismatched index card, a bad J5 record, a changed chip menu, or a cameo sender.
        Messages name the field or note id only, never note content.
    """
    raw = _read_json(seed_json_path)
    initial_now = _as_aware_datetime("parse_clock", "demo_start_date", raw["demo_start_date"])
    people = _parse_models("parse_people", "people", Person, _as_list("parse_people", "people", raw["people"]))
    relationships = _parse_models(
        "parse_relationships", "relationships", Relationship,
        _as_list("parse_relationships", "relationships", raw["relationships"]),
    )  # fmt: skip
    events = _parse_events(_as_list("parse_events", "events", raw["events"]))
    chips = _parse_chips(_as_list("parse_chips", "chips", raw["chips"]))
    contributions = _parse_models(
        "parse_contributions", "contributions", Contribution,
        _as_list("parse_contributions", "contributions", raw["contributions"]),
    )  # fmt: skip
    _check_contributions(people, relationships, events, contributions)
    return SeedData(initial_now, people, relationships, events, chips, contributions)


def build_seed_template(seed_json_path: Path, seed_db_path: Path) -> SeedData:
    """Load seed.json and write the seed.db template atomically through C4.

    IN: seed_json_path (Path), seed_db_path (Path; its directory must exist; no default).
    OUT: the SeedData that was written. Calling it again rebuilds an identical template.
    FAILS-WITH: any AppError from load_seed, or AppError (C4, build_seed_db) if writing fails;
        the previous seed.db is then unchanged.
    """
    if not isinstance(seed_db_path, Path):
        raise _fail("build_template", "seed_db_path must be a Path")
    data = load_seed(seed_json_path)
    build_seed_db(
        seed_db_path,
        people=list(data.people),
        relationships=list(data.relationships),
        contributions=list(data.contributions),
        initial_now=data.initial_now,
    )
    return data


def reset_demo(manager: SandboxManager, session_id: str, now: datetime) -> None:
    """Reset one visitor's sandbox (notes, nudges, clock) to the seed state.

    IN: manager (SandboxManager), session_id (str), now (aware datetime from the caller).
    OUT: None. FAILS-WITH: AppError (C14, validate_manager) if manager has the wrong type; otherwise
        the AppError from C4 reset (SANDBOX_NOT_FOUND, CONFIG_MISSING, or VALIDATION_ERROR).
    """
    if not isinstance(manager, SandboxManager):
        raise _fail("validate_manager", "manager must be a SandboxManager")
    manager.reset(session_id, now)


def advance_demo_clock(repo: SandboxRepository, delta: timedelta) -> ClockState:
    """Move the visitor's demo clock forward and store it.

    IN: repo (open SandboxRepository), delta (zero or positive timedelta).
    OUT: the stored ClockState. FAILS-WITH: AppError (C14, validate_repo) on a wrong repo type;
        AppError (C3, validate_delta or advance_clock) on a bad delta.
    """
    if not isinstance(repo, SandboxRepository):
        raise _fail("validate_repo", "repo must be a SandboxRepository")
    return repo.set_clock(advance_clock(repo.get_clock(), delta))
