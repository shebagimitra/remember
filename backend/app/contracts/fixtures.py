"""
Purpose: One valid, clearly synthetic FIXTURE: example and builder for every contract.
Input: Optional keyword overrides passed to a make_<model> builder.
Output: Validated frozen models, one FIXTURE_* constant per model, and the FIXTURES registry.
Called by: Tests and every component that needs a valid example without a database or a model.
Calls: Every contracts module; datetime and typing from the standard library.
If it breaks check: The model the failing builder validates against. Builders never repair an
    override: an invalid override raises ValidationError. Free text must start with "FIXTURE:".
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final, TypeVar

from ._base import ContractModel
from .api import (
    AppStateResponse,
    CheckinAcceptedResponse,
    CheckinPollResponse,
    CheckinRequest,
    SessionResponse,
)
from .contributions import Contribution, ContributionCreate, IndexCard
from .decision import CrisisPayload, Decision, ErrorPayload, NonePayload, RevealPayload
from .errors import RESTING_MESSAGE, ErrorInfo
from .evals import EvalRunResult, EvalScenario, EvalSummaryReport
from .intent import IntentAndDirection, IntentCard, RevealDirection
from .interactions import (
    ChipDefinition,
    ClockState,
    DailyPromptCard,
    InterviewStepRequest,
    InterviewStepResponse,
    NudgeRecord,
)
from .people import Person, Relationship
from .pipeline import CandidateShortlist, EventContext
from .scenes import SceneEntry, SceneManifest
from .vocab import (
    AccessoryId,
    ContributionType,
    DecisionTier,
    EmotionalJob,
    ErrorCode,
    GhostMoodId,
    IntentPreference,
    PaletteId,
    SceneId,
    Situation,
    SpeedId,
    Tone,
)

M = TypeVar("M", bound=ContractModel)

FIXTURE_NOW: Final = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
_FIXTURE_TEXT: Final = "FIXTURE: You did great today."


def _build(model: type[M], base: Mapping[str, Any], overrides: Mapping[str, Any]) -> M:
    """IN: a model, a valid base dict, overrides. OUT: model.model_validate of the merged dict.

    FAILS-WITH: ValidationError when the merged dict breaks the model. Nothing is repaired.
    """
    return model.model_validate({**base, **overrides})


def _index_card_data() -> dict[str, Any]:
    return {
        "contribution_id": "c_fix_1",
        "summary": "FIXTURE: warm reassurance note",
        "emotional_jobs": [EmotionalJob.COMFORT],
        "suits": [Situation.HARD_DAY],
        "avoid_when": [Situation.WANTS_SPACE],
        "tone": [Tone.WARM],
        "reveal_safe": True,
        "media_text": None,
    }


def _contribution_data() -> dict[str, Any]:
    return {
        "id": "c_fix_1",
        "sender_id": "p_sam",
        "recipient_id": "p_maya",
        "type": ContributionType.NOTE,
        "text": _FIXTURE_TEXT,
        "media_path": None,
        "caption": None,
        "event_id": None,
        "unlock_at": None,
        "index_card": _index_card_data(),
        "reveal_safe": True,
    }


def _intent_data() -> dict[str, Any]:
    return {
        "feeling": ["FIXTURE: tired"],
        "event": None,
        "tone_wanted": [Tone.WARM],
        "person_mentioned": None,
        "person_requested": None,
        "preference": IntentPreference.COMFORT,
        "crisis_flag": False,
        "topic_label": "FIXTURE: rough day",
    }


def _direction_data() -> dict[str, Any]:
    return {
        "scene": SceneId.LANTERN,
        "palette": PaletteId.WARM,
        "speed": SpeedId.SLOW,
        "accessory": AccessoryId.SCARF,
        "ghost_mood": GhostMoodId.SLEEPY,
        "caption_id": 0,
    }


def _intent_and_direction_data() -> dict[str, Any]:
    return {"intent": _intent_data(), "direction": _direction_data()}


def _person_data() -> dict[str, Any]:
    return {"id": "p_maya", "name": "FIXTURE: Maya", "avatar_key": "maya"}


def _relationship_data() -> dict[str, Any]:
    return {"sender_id": "p_sam", "recipient_id": "p_maya", "label": "FIXTURE: close friend"}


def _reveal_data() -> dict[str, Any]:
    return {
        "kind": "reveal",
        "tier": "strong",
        "framing": None,
        "sender_name": "FIXTURE: Sam",
        "type": ContributionType.NOTE,
        "text": _FIXTURE_TEXT,
        "media_url": None,
        "caption": None,
    }


def _none_data() -> dict[str, Any]:
    return {"kind": "none", "message": "FIXTURE: nothing to show right now", "nudge_eligible": False}


def _crisis_data() -> dict[str, Any]:
    return {"kind": "crisis", "message": "FIXTURE: please reach out to someone who can help"}


def _error_data() -> dict[str, Any]:
    return {
        "kind": "error",
        "code": ErrorCode.MODEL_TIMEOUT,
        "message": RESTING_MESSAGE,
        "retryable": True,
    }


def _chip_data() -> dict[str, Any]:
    return {
        "id": "chip_fix_1",
        "label": "FIXTURE: rough day",
        "emotional_job": EmotionalJob.COMFORT,
        "default_scene": SceneId.LANTERN,
        "preset_intent": _intent_and_direction_data(),
    }


def _scene_entry_data(scene: SceneId) -> dict[str, Any]:
    return {
        "id": scene,
        "palettes": [PaletteId.WARM, PaletteId.COOL],
        "captions": [f"FIXTURE: {scene.value} caption {index}" for index in range(6)],
        "assets": [f"assets/scenes/{scene.value}/room.svg"],
    }


def make_person(**overrides: Any) -> Person:
    return _build(Person, _person_data(), overrides)


def make_relationship(**overrides: Any) -> Relationship:
    return _build(Relationship, _relationship_data(), overrides)


def make_index_card(**overrides: Any) -> IndexCard:
    return _build(IndexCard, _index_card_data(), overrides)


def make_contribution(**overrides: Any) -> Contribution:
    return _build(Contribution, _contribution_data(), overrides)


def make_contribution_create(**overrides: Any) -> ContributionCreate:
    base = {
        key: value
        for key, value in _contribution_data().items()
        if key not in {"id", "index_card", "reveal_safe"}
    }
    return _build(ContributionCreate, base, overrides)


def make_intent_card(**overrides: Any) -> IntentCard:
    return _build(IntentCard, _intent_data(), overrides)


def make_reveal_direction(**overrides: Any) -> RevealDirection:
    return _build(RevealDirection, _direction_data(), overrides)


def make_intent_and_direction(**overrides: Any) -> IntentAndDirection:
    return _build(IntentAndDirection, _intent_and_direction_data(), overrides)


def make_event_context(**overrides: Any) -> EventContext:
    return _build(EventContext, {"event_id": None, "sender_filter_id": None}, overrides)


def make_candidate_shortlist(**overrides: Any) -> CandidateShortlist:
    base = {"candidates": [_contribution_data()], "allowed_ids": frozenset({"c_fix_1"})}
    return _build(CandidateShortlist, base, overrides)


def make_decision(**overrides: Any) -> Decision:
    base = {
        "decision": DecisionTier.STRONG,
        "contribution_id": "c_fix_1",
        "reason": "FIXTURE: matches comfort need",
        "tone_ok": True,
    }
    return _build(Decision, base, overrides)


def make_reveal(**overrides: Any) -> RevealPayload:
    return _build(RevealPayload, _reveal_data(), overrides)


def make_none(**overrides: Any) -> NonePayload:
    return _build(NonePayload, _none_data(), overrides)


def make_crisis(**overrides: Any) -> CrisisPayload:
    return _build(CrisisPayload, _crisis_data(), overrides)


def make_error(**overrides: Any) -> ErrorPayload:
    return _build(ErrorPayload, _error_data(), overrides)


def make_error_info(**overrides: Any) -> ErrorInfo:
    base = {
        "component": "C5",
        "step": "fit_decide",
        "code": ErrorCode.MODEL_TIMEOUT,
        "message_dev": "FIXTURE: provider timeout",
        "user_message": RESTING_MESSAGE,
        "retryable": True,
    }
    return _build(ErrorInfo, base, overrides)


def make_interview_step_request(**overrides: Any) -> InterviewStepRequest:
    base = {
        "person_id": "p_sam",
        "action": "answer",
        "answer_text": "FIXTURE: a story about a bike",
    }
    return _build(InterviewStepRequest, base, overrides)


def make_interview_step_response(**overrides: Any) -> InterviewStepResponse:
    base = {
        "person_id": "p_sam",
        "question": "FIXTURE: What do you remember about that day?",
        "topic": "FIXTURE: childhood",
        "depth": 1,
        "done": False,
    }
    return _build(InterviewStepResponse, base, overrides)


def make_daily_prompt_card(**overrides: Any) -> DailyPromptCard:
    base = {
        "person_id": "p_maya",
        "person_name": "FIXTURE: Maya",
        "prompt_text": "FIXTURE: Is there a story about school?",
        "source_context_id": None,
    }
    return _build(DailyPromptCard, base, overrides)


def make_nudge_record(**overrides: Any) -> NudgeRecord:
    base = {
        "id": "n_fix_1",
        "sender_id": "p_sam",
        "recipient_id": "p_maya",
        "prompt_text": "FIXTURE: Maybe leave a note about hard days.",
    }
    return _build(NudgeRecord, base, overrides)


def make_clock_state(**overrides: Any) -> ClockState:
    return _build(ClockState, {"now": FIXTURE_NOW}, overrides)


def make_chip_definition(**overrides: Any) -> ChipDefinition:
    return _build(ChipDefinition, _chip_data(), overrides)


def make_session_response(**overrides: Any) -> SessionResponse:
    return _build(SessionResponse, {"session_id": "s_fix_1"}, overrides)


def make_app_state_response(**overrides: Any) -> AppStateResponse:
    base = {
        "people": [_person_data()],
        "relationships": [_relationship_data()],
        "now": FIXTURE_NOW,
        "chips": [_chip_data()],
    }
    return _build(AppStateResponse, base, overrides)


def make_checkin_request(**overrides: Any) -> CheckinRequest:
    base = {
        "recipient_id": "p_maya",
        "text": "FIXTURE: rough day",
        "chip_id": None,
        "person_filter_id": None,
    }
    return _build(CheckinRequest, base, overrides)


def make_checkin_accepted_response(**overrides: Any) -> CheckinAcceptedResponse:
    base = {"result_id": "r_fix_1", "direction": _direction_data()}
    return _build(CheckinAcceptedResponse, base, overrides)


def make_checkin_poll_response(**overrides: Any) -> CheckinPollResponse:
    return _build(CheckinPollResponse, {"status": "ready", "result": _reveal_data()}, overrides)


def make_scene_entry(**overrides: Any) -> SceneEntry:
    return _build(SceneEntry, _scene_entry_data(SceneId.LANTERN), overrides)


def make_scene_manifest(**overrides: Any) -> SceneManifest:
    base = {"scenes": [_scene_entry_data(scene) for scene in SceneId]}
    return _build(SceneManifest, base, overrides)


def make_eval_scenario(**overrides: Any) -> EvalScenario:
    base = {
        "id": "e_fix_1",
        "split": "dev",
        "check_in": "FIXTURE: I had a rough day",
        "recipient_id": "p_maya",
        "person_filter_id": None,
        "event_id": None,
        "acceptable": ["c_fix_1"],
        "must_not_show": ["any_other_sender"],
    }
    return _build(EvalScenario, base, overrides)


def make_eval_run_result(**overrides: Any) -> EvalRunResult:
    base = {
        "scenario_id": "e_fix_1",
        "approach": "harness",
        "repeat_index": 0,
        "chosen_id": "c_fix_1",
        "verdict": "acceptable",
        "latency_ms": 12,
    }
    return _build(EvalRunResult, base, overrides)


def make_eval_summary_report(**overrides: Any) -> EvalSummaryReport:
    base = {
        "run_id": "run_fix_1",
        "split": "dev",
        "model_name": "FIXTURE: model",
        "repeats": 3,
        "raw_counts": {"harness": {"acceptable": 3}},
        "consistency_counts": {"e_fix_1": 3},
    }
    return _build(EvalSummaryReport, base, overrides)


FIXTURE_PERSON: Final = make_person()
FIXTURE_RELATIONSHIP: Final = make_relationship()
FIXTURE_INDEX_CARD: Final = make_index_card()
FIXTURE_CONTRIBUTION: Final = make_contribution()
FIXTURE_CONTRIBUTION_CREATE: Final = make_contribution_create()
FIXTURE_INTENT_CARD: Final = make_intent_card()
FIXTURE_REVEAL_DIRECTION: Final = make_reveal_direction()
FIXTURE_INTENT_AND_DIRECTION: Final = make_intent_and_direction()
FIXTURE_EVENT_CONTEXT: Final = make_event_context()
FIXTURE_CANDIDATE_SHORTLIST: Final = make_candidate_shortlist()
FIXTURE_DECISION: Final = make_decision()
FIXTURE_REVEAL: Final = make_reveal()
FIXTURE_NONE: Final = make_none()
FIXTURE_CRISIS: Final = make_crisis()
FIXTURE_ERROR: Final = make_error()
FIXTURE_ERROR_INFO: Final = make_error_info()
FIXTURE_INTERVIEW_STEP_REQUEST: Final = make_interview_step_request()
FIXTURE_INTERVIEW_STEP_RESPONSE: Final = make_interview_step_response()
FIXTURE_DAILY_PROMPT_CARD: Final = make_daily_prompt_card()
FIXTURE_NUDGE_RECORD: Final = make_nudge_record()
FIXTURE_CLOCK_STATE: Final = make_clock_state()
FIXTURE_CHIP_DEFINITION: Final = make_chip_definition()
FIXTURE_SESSION_RESPONSE: Final = make_session_response()
FIXTURE_APP_STATE_RESPONSE: Final = make_app_state_response()
FIXTURE_CHECKIN_REQUEST: Final = make_checkin_request()
FIXTURE_CHECKIN_ACCEPTED_RESPONSE: Final = make_checkin_accepted_response()
FIXTURE_CHECKIN_POLL_RESPONSE: Final = make_checkin_poll_response()
FIXTURE_SCENE_ENTRY: Final = make_scene_entry()
FIXTURE_SCENE_MANIFEST: Final = make_scene_manifest()
FIXTURE_EVAL_SCENARIO: Final = make_eval_scenario()
FIXTURE_EVAL_RUN_RESULT: Final = make_eval_run_result()
FIXTURE_EVAL_SUMMARY_REPORT: Final = make_eval_summary_report()

FIXTURES: Final[Mapping[str, ContractModel]] = {
    "person": FIXTURE_PERSON,
    "relationship": FIXTURE_RELATIONSHIP,
    "index_card": FIXTURE_INDEX_CARD,
    "contribution": FIXTURE_CONTRIBUTION,
    "contribution_create": FIXTURE_CONTRIBUTION_CREATE,
    "intent_card": FIXTURE_INTENT_CARD,
    "reveal_direction": FIXTURE_REVEAL_DIRECTION,
    "intent_and_direction": FIXTURE_INTENT_AND_DIRECTION,
    "event_context": FIXTURE_EVENT_CONTEXT,
    "candidate_shortlist": FIXTURE_CANDIDATE_SHORTLIST,
    "decision": FIXTURE_DECISION,
    "reveal": FIXTURE_REVEAL,
    "none": FIXTURE_NONE,
    "crisis": FIXTURE_CRISIS,
    "error": FIXTURE_ERROR,
    "error_info": FIXTURE_ERROR_INFO,
    "interview_step_request": FIXTURE_INTERVIEW_STEP_REQUEST,
    "interview_step_response": FIXTURE_INTERVIEW_STEP_RESPONSE,
    "daily_prompt_card": FIXTURE_DAILY_PROMPT_CARD,
    "nudge_record": FIXTURE_NUDGE_RECORD,
    "clock_state": FIXTURE_CLOCK_STATE,
    "chip_definition": FIXTURE_CHIP_DEFINITION,
    "session_response": FIXTURE_SESSION_RESPONSE,
    "app_state_response": FIXTURE_APP_STATE_RESPONSE,
    "checkin_request": FIXTURE_CHECKIN_REQUEST,
    "checkin_accepted_response": FIXTURE_CHECKIN_ACCEPTED_RESPONSE,
    "checkin_poll_response": FIXTURE_CHECKIN_POLL_RESPONSE,
    "scene_entry": FIXTURE_SCENE_ENTRY,
    "scene_manifest": FIXTURE_SCENE_MANIFEST,
    "eval_scenario": FIXTURE_EVAL_SCENARIO,
    "eval_run_result": FIXTURE_EVAL_RUN_RESULT,
    "eval_summary_report": FIXTURE_EVAL_SUMMARY_REPORT,
}
