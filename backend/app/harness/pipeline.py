"""
Purpose: Async coordinator of one recipient check-in. Runs eligibility (C2) alongside intent reading
    (C8), or uses the fixed chip preset, then runs the shortlist (C9), fit decision (C10), and trust
    gate (C6) in a background task. Builds no text of its own; every result comes from C6.
Input: request (CheckinRequest), now (aware datetime), store (CheckinStore), client (ModelClient),
    resources (PipelineResources), checkin_id (str).
Output: CheckinStart with an immediate RevealDirection (None when the intent stage failed) and an
    asyncio.Task that resolves to exactly one CheckinResult, or AppError with component C11 for an
    invalid argument.
Called by: The API layer (C12) and the eval harness (C18).
Calls: backend.app.clock, backend.app.devlog, backend.app.contracts.*, backend.app.harness.eligibility,
    filter, fit, intent, trust (public functions only), backend.app.models.adapter (ModelClient
    protocol only).
If it breaks check: docs/build_guide.md section C11 and
    .kiro/specs/c11-pipeline-orchestrator/requirements.md. No clock, no environment, no database
    import, no retry. All store reads finish before start_checkin returns. Logs and errors never carry
    check-in text, note text, ids, or counts.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Generic, Protocol, TypeVar, runtime_checkable

from backend.app.clock import require_aware_now
from backend.app.contracts.api import CheckinRequest
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import CheckinResult, Decision, error_payload_from
from backend.app.contracts.errors import AppError
from backend.app.contracts.intent import IntentAndDirection, IntentCard, RevealDirection
from backend.app.contracts.interactions import ChipDefinition
from backend.app.contracts.people import Person
from backend.app.contracts.pipeline import CandidateShortlist, EventContext
from backend.app.contracts.scenes import SceneManifest
from backend.app.contracts.vocab import ErrorCode, IntentPreference
from backend.app.devlog import get_logger
from backend.app.harness.eligibility import eligible
from backend.app.harness.filter import build_shortlist
from backend.app.harness.fit import decide_fit
from backend.app.harness.intent import read_intent
from backend.app.harness.trust import verify_and_build_result
from backend.app.models.adapter import ModelClient

__all__ = ["COMPONENT", "CheckinStart", "CheckinStore", "PipelineResources", "start_checkin"]

COMPONENT: Final[str] = "C11"

_INTENT_STEP: Final[str] = "intent_stage"
_ELIGIBILITY_STEP: Final[str] = "eligibility_stage"
_LOG_EVENT: Final[str] = "pipeline_stage_failed"
_EMPTY_SHORTLIST: Final[CandidateShortlist] = CandidateShortlist(candidates=[], allowed_ids=frozenset())
_ERROR_INTENT: Final[IntentCard] = IntentCard(
    feeling=[],
    event=None,
    tone_wanted=[],
    person_mentioned=None,
    person_requested=None,
    preference=IntentPreference.NONE,
    crisis_flag=False,
    topic_label="pipeline error",
)

_T = TypeVar("_T")


@runtime_checkable
class CheckinStore(Protocol):
    """The two synchronous store reads the pipeline makes. C4 SandboxRepository satisfies it."""

    def list_people(self) -> list[Person]: ...

    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]: ...


@dataclass(frozen=True)
class PipelineResources:
    """Fixed inputs loaded once at start-up by the caller. C11 reads no file."""

    manifest: SceneManifest
    chips: tuple[ChipDefinition, ...]
    intent_prompt: str
    fit_prompt: str


@dataclass(frozen=True)
class CheckinStart:
    """The scene to start loading and the task that resolves to the single check-in result.

    `direction` is None if and only if the intent stage failed; `result` then resolves to an
    ErrorPayload. `result` never ends with an exception.
    """

    direction: RevealDirection | None
    result: asyncio.Task[CheckinResult]


@dataclass(frozen=True)
class _Attempt(Generic[_T]):
    value: _T | None
    error: AppError | None


_LOGGER = get_logger(COMPONENT)


def _error(step: str, code: ErrorCode, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _invalid(step: str, message_dev: str) -> AppError:
    return _error(step, ErrorCode.VALIDATION_ERROR, message_dev)


def _as_app_error(step: str, exc: Exception) -> AppError:
    if isinstance(exc, AppError):
        return exc
    wrapped = _invalid(step, f"an unexpected {type(exc).__name__} was raised in this stage")
    wrapped.__cause__ = exc
    return wrapped


def _log_failure(err: AppError) -> None:
    _LOGGER.error(
        _LOG_EVENT,
        extra={
            "fields": {
                "component": err.component,
                "step": err.step,
                "code": err.code.value,
                "retryable": err.retryable,
            }
        },
    )


async def _guard(step: str, work: Awaitable[_T]) -> _Attempt[_T]:
    try:
        return _Attempt(value=await work, error=None)
    except Exception as exc:
        err = _as_app_error(step, exc)
        _log_failure(err)
        return _Attempt(value=None, error=err)


def _find_chip(chip_id: str, resources: PipelineResources) -> ChipDefinition:
    matches = [chip for chip in resources.chips if chip.id == chip_id]
    if len(matches) != 1:
        raise _invalid("resolve_chip", "the chip id does not match exactly one known chip")
    return matches[0]


async def _load_people(store: CheckinStore, recipient_id: str) -> list[Person]:
    people = store.list_people()
    if all(person.id != recipient_id for person in people):
        raise _invalid("resolve_recipient", "the recipient is not a known person")
    return people


async def _intent_stage(
    request: CheckinRequest,
    people: list[Person],
    resources: PipelineResources,
    client: ModelClient,
) -> IntentAndDirection:
    if request.chip_id is not None:
        return _find_chip(request.chip_id, resources).preset_intent
    if request.text is None:
        raise _invalid("resolve_text", "the request has neither text nor chip")
    return await read_intent(request.text, people, resources.manifest, client, resources.intent_prompt)


async def _eligibility_stage(
    request: CheckinRequest, now: datetime, store: CheckinStore
) -> list[Contribution]:
    pool = store.list_contributions_for_recipient(request.recipient_id)
    return eligible(
        pool,
        request.recipient_id,
        now,
        EventContext(event_id=None, sender_filter_id=request.person_filter_id),
    )


async def _shortlist_stage(eligible_notes: list[Contribution], intent: IntentCard) -> CandidateShortlist:
    return build_shortlist(eligible_notes, intent)


def _checkin_text(request: CheckinRequest, resources: PipelineResources) -> str:
    if request.chip_id is not None:
        return _find_chip(request.chip_id, resources).label
    if request.text is None:
        raise _invalid("resolve_text", "the request has neither text nor chip")
    return request.text


def _trust(
    decision: Decision | None,
    shortlist: CandidateShortlist,
    intent: IntentCard,
    people_map: Mapping[str, Person],
    error: AppError | None,
    recipient_id: str,
    checkin_id: str,
) -> CheckinResult:
    try:
        result, _nudge = verify_and_build_result(
            decision,
            shortlist,
            intent,
            people_map,
            error,
            recipient_id=recipient_id,
            nudge_sender_id=None,
            nudge_id=checkin_id,
        )
    except AppError as err:
        _log_failure(err)
        result, _nudge = verify_and_build_result(
            None,
            shortlist,
            intent,
            people_map,
            err,
            recipient_id=recipient_id,
            nudge_sender_id=None,
            nudge_id=checkin_id,
        )
    return result


async def _run_checkin(
    request: CheckinRequest,
    intent_attempt: _Attempt[IntentAndDirection],
    eligible_attempt: _Attempt[list[Contribution]],
    people_map: Mapping[str, Person],
    client: ModelClient,
    resources: PipelineResources,
    checkin_id: str,
) -> CheckinResult:
    recipient_id = request.recipient_id
    intent_value = intent_attempt.value
    if intent_attempt.error is not None or intent_value is None:
        return _trust(None, _EMPTY_SHORTLIST, _ERROR_INTENT, people_map, intent_attempt.error, recipient_id, checkin_id)
    intent = intent_value.intent

    if intent.crisis_flag:
        return _trust(None, _EMPTY_SHORTLIST, intent, people_map, None, recipient_id, checkin_id)

    eligible_notes = eligible_attempt.value
    if eligible_attempt.error is not None or eligible_notes is None:
        return _trust(None, _EMPTY_SHORTLIST, intent, people_map, eligible_attempt.error, recipient_id, checkin_id)

    shortlist_attempt = await _guard("build_shortlist", _shortlist_stage(eligible_notes, intent))
    shortlist = shortlist_attempt.value
    if shortlist_attempt.error is not None or shortlist is None:
        return _trust(None, _EMPTY_SHORTLIST, intent, people_map, shortlist_attempt.error, recipient_id, checkin_id)

    fit_attempt = await _guard(
        "decide_fit",
        decide_fit(_checkin_text(request, resources), intent, shortlist, client, resources.fit_prompt),
    )
    if fit_attempt.error is not None:
        return _trust(None, shortlist, intent, people_map, fit_attempt.error, recipient_id, checkin_id)
    return _trust(fit_attempt.value, shortlist, intent, people_map, None, recipient_id, checkin_id)


async def _finish(
    request: CheckinRequest,
    intent_attempt: _Attempt[IntentAndDirection],
    eligible_attempt: _Attempt[list[Contribution]],
    people_map: Mapping[str, Person],
    client: ModelClient,
    resources: PipelineResources,
    checkin_id: str,
) -> CheckinResult:
    try:
        return await _run_checkin(
            request, intent_attempt, eligible_attempt, people_map, client, resources, checkin_id
        )
    except Exception as exc:
        err = _as_app_error("finish", exc)
        _log_failure(err)
        return error_payload_from(err)


def _validate(
    request: object,
    now: object,
    store: object,
    client: object,
    resources: object,
    checkin_id: object,
) -> None:
    if not isinstance(request, CheckinRequest):
        raise _invalid("validate_request", "request must be a CheckinRequest")
    require_aware_now(now, component=COMPONENT, step="validate_now")
    if not callable(getattr(store, "list_people", None)) or not callable(
        getattr(store, "list_contributions_for_recipient", None)
    ):
        raise _invalid("validate_store", "store must provide list_people and list_contributions_for_recipient")
    if not inspect.iscoroutinefunction(getattr(client, "generate", None)):
        raise _invalid("validate_client", "client must provide an awaitable generate method")
    if (
        not isinstance(resources, PipelineResources)
        or not isinstance(resources.manifest, SceneManifest)
        or not isinstance(resources.chips, tuple)
        or not all(isinstance(chip, ChipDefinition) for chip in resources.chips)
        or not isinstance(resources.intent_prompt, str)
        or resources.intent_prompt.strip() == ""
        or not isinstance(resources.fit_prompt, str)
        or resources.fit_prompt.strip() == ""
    ):
        raise _invalid("validate_resources", "resources must be a valid PipelineResources")
    if not isinstance(checkin_id, str) or checkin_id == "":
        raise _invalid("validate_checkin_id", "checkin_id must be a non-empty string")


async def start_checkin(
    request: CheckinRequest,
    now: datetime,
    store: CheckinStore,
    client: ModelClient,
    resources: PipelineResources,
    checkin_id: str,
) -> CheckinStart:
    """Start one check-in: return the scene direction now and the result as a background task.

    IN: request (CheckinRequest), now (timezone-aware datetime from the demo clock), store
        (CheckinStore, open until this coroutine returns), client (ModelClient with an async
        generate method), resources (PipelineResources), checkin_id (non-empty str, used as the
        C6 nudge id).
    OUT: CheckinStart. `direction` is the scene to load, or None when the intent stage (or the
        people read) failed. `result` is a task that resolves to exactly one CheckinResult and never
        raises. Every store read is finished when this returns; the task makes no store call.
    FAILS-WITH: AppError with component C11, code VALIDATION_ERROR, retryable False at step
        validate_request, validate_now, validate_store, validate_client, validate_resources, or
        validate_checkin_id, before any store or client call. Every later failure becomes an
        ErrorPayload (or a CrisisPayload for a crisis intent) in the result task.
    """
    # Input validation happens first, before the store is read or any task is created
    _validate(request, now, store, client, resources, checkin_id)

    people_attempt = await _guard("load_people", _load_people(store, request.recipient_id))
    people = people_attempt.value
    if people_attempt.error is not None or people is None:
        failed_task = asyncio.create_task(
            _finish(
                request,
                _Attempt(value=None, error=people_attempt.error),
                _Attempt(value=None, error=people_attempt.error),
                {},
                client,
                resources,
                checkin_id,
            )
        )
        return CheckinStart(direction=None, result=failed_task)
    people_map = {person.id: person for person in people}

    intent_task = asyncio.create_task(
        _guard(_INTENT_STEP, _intent_stage(request, people, resources, client))
    )
    eligibility_task = asyncio.create_task(
        _guard(_ELIGIBILITY_STEP, _eligibility_stage(request, now, store))
    )
    intent_attempt, eligible_attempt = await asyncio.gather(intent_task, eligibility_task)

    intent_value = intent_attempt.value
    direction = intent_value.direction if intent_value is not None else None
    result_task = asyncio.create_task(
        _finish(request, intent_attempt, eligible_attempt, people_map, client, resources, checkin_id)
    )
    return CheckinStart(direction=direction, result=result_task)
