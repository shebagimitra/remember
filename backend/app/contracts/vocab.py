"""
Purpose: Closed vocabularies (enums) shared by every Remember component.
Input: Nothing at runtime; member lists come from docs/build_guide.md section 1.1.
Output: Twelve StrEnum classes and FIXTURE_ENUMS (enum class name to a tuple of all members).
Called by: Every contracts module, the harness components, scripts/check_assets.py, the evals.
Calls: Python standard library (enum, collections.abc, typing).
If it breaks check: docs/build_guide.md section 1.1 and the per-scene scenes.json files under
    assets/scenes/load_screen_bundles/ (SceneId, PaletteId, SpeedId, AccessoryId, GhostMoodId).
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Final


class EmotionalJob(StrEnum):
    REASSURANCE = "reassurance"
    RECOGNITION = "recognition"
    CELEBRATION = "celebration"
    COMFORT = "comfort"
    HUMOR = "humor"
    ADMIRATION = "admiration"
    PRIDE = "pride"
    SELF_BELIEF = "self_belief"
    SHARED_MEMORY = "shared_memory"
    THINKING_OF_YOU = "thinking_of_you"
    PATIENCE = "patience"
    UNCONDITIONAL_LOVE = "unconditional_love"
    GRATITUDE = "gratitude"
    ENCOURAGEMENT = "encouragement"
    RECONCILIATION = "reconciliation"
    SPACE_RESPECT = "space_respect"


class Situation(StrEnum):
    AFTER_EMBARRASSMENT = "after_embarrassment"
    AFTER_SUCCESS = "after_success"
    HARD_DAY = "hard_day"
    DULL_DAY = "dull_day"
    PRE_EVENT_NERVES = "pre_event_nerves"
    SELF_DOUBT = "self_doubt"
    LONELINESS = "loneliness"
    WANTS_TO_RECONCILE = "wants_to_reconcile"
    WANTS_SPACE = "wants_space"
    HEARTBREAK = "heartbreak"
    ANGER_AT_SENDER = "anger_at_sender"
    LIGHT_MOOD = "light_mood"


class Tone(StrEnum):
    WARM = "warm"
    GENTLE = "gentle"
    PLAYFUL = "playful"
    SERIOUS = "serious"
    TENDER = "tender"
    DIRECT = "direct"


class IntentPreference(StrEnum):
    COMFORT = "comfort"
    RECONCILE = "reconcile"
    SPACE = "space"
    CELEBRATE = "celebrate"
    DISTRACTION = "distraction"
    NONE = "none"


class SceneId(StrEnum):
    LANTERN = "lantern"
    FOG = "fog"
    FIREFLY = "firefly"
    PUMPKIN = "pumpkin"


class PaletteId(StrEnum):
    WARM = "warm"
    COOL = "cool"
    BRIGHT = "bright"


class SpeedId(StrEnum):
    SLOW = "slow"
    NORMAL = "normal"
    LIVELY = "lively"


class AccessoryId(StrEnum):
    NONE = "none"
    SCARF = "scarf"
    PARTY_HAT = "party_hat"
    BANDAGE_CAP = "bandage_cap"
    TINY_CAPE = "tiny_cape"


class GhostMoodId(StrEnum):
    SLEEPY = "sleepy"
    SHY = "shy"
    CHEERFUL = "cheerful"
    CHEEKY = "cheeky"


class DecisionTier(StrEnum):
    STRONG = "strong"
    NEAR = "near"
    NONE = "none"


class ContributionType(StrEnum):
    NOTE = "note"
    PHOTO = "photo"
    VOICE = "voice"
    MEMORY = "memory"
    EVENT_NOTE = "event_note"


class ErrorCode(StrEnum):
    MODEL_INVALID_OUTPUT = "MODEL_INVALID_OUTPUT"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_RATE_LIMIT = "MODEL_RATE_LIMIT"
    MODEL_PROVIDER_ERROR = "MODEL_PROVIDER_ERROR"
    CONFIG_MISSING = "CONFIG_MISSING"
    SANDBOX_NOT_FOUND = "SANDBOX_NOT_FOUND"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    TRUST_VIOLATION = "TRUST_VIOLATION"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    DAILY_CAP_EXCEEDED = "DAILY_CAP_EXCEEDED"


_VOCABULARIES: Final[tuple[type[StrEnum], ...]] = (
    EmotionalJob,
    Situation,
    Tone,
    IntentPreference,
    SceneId,
    PaletteId,
    SpeedId,
    AccessoryId,
    GhostMoodId,
    DecisionTier,
    ContributionType,
    ErrorCode,
)

FIXTURE_ENUMS: Final[Mapping[str, tuple[StrEnum, ...]]] = {
    vocabulary.__name__: tuple(vocabulary) for vocabulary in _VOCABULARIES
}
