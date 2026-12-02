"""
Purpose: Contracts for the parsed check-in intent and the scene direction chosen for it.
Input: Model output JSON (parsed once by C5) or pre-written chip presets.
Output: Frozen IntentCard, RevealDirection, and IntentAndDirection models.
Called by: C2, C6, C8, C9, C10, C11, C12, C16 and the ChipDefinition and API contracts.
Calls: _base (ContractModel, Label), vocab, pydantic.
If it breaks check: docs/build_guide.md section 1.6. RevealDirection has no free-text field
    by design, and caption_id must stay an integer from 0 to 5.
"""

from pydantic import Field, StrictBool, StrictInt

from ._base import ContractModel, Label
from .vocab import (
    AccessoryId,
    GhostMoodId,
    IntentPreference,
    PaletteId,
    SceneId,
    SpeedId,
    Tone,
)


class IntentCard(ContractModel):
    """What the recipient seems to need, in coarse terms.

    IN: feeling words, optional event and people, preference, crisis_flag, topic_label.
    OUT: frozen IntentCard. FAILS-WITH: ValidationError on a blank topic_label or an unknown
    tone or preference.
    """

    feeling: list[Label]
    event: Label | None
    tone_wanted: list[Tone]
    person_mentioned: Label | None
    person_requested: Label | None
    preference: IntentPreference
    crisis_flag: StrictBool
    topic_label: Label


class RevealDirection(ContractModel):
    """Scene choices for a reveal. Vocabulary members and a caption index only.

    IN: scene, palette, speed, accessory, ghost_mood, caption_id.
    OUT: frozen RevealDirection. FAILS-WITH: ValidationError on an unknown member or a
    caption_id outside 0 to 5 or not an integer.
    """

    scene: SceneId
    palette: PaletteId
    speed: SpeedId
    accessory: AccessoryId
    ghost_mood: GhostMoodId
    caption_id: StrictInt = Field(ge=0, le=5)


class IntentAndDirection(ContractModel):
    """The single parsed model output for a check-in.

    IN: intent and direction. OUT: frozen IntentAndDirection.
    FAILS-WITH: ValidationError from either part.
    """

    intent: IntentCard
    direction: RevealDirection
