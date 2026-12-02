"""C13 unit tests: the interview state machine and the daily prompt card.

Purpose: Prove answer, skip and stop transitions, the depth cap, loud validation errors, and the
    deterministic daily prompt.
Input: `FIXTURE:` requests, people and contributions built with the C1 fixture builders.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c13`, `python scripts/verify.py`.
Calls: `backend.app.demo.interview`, `backend.app.contracts.*`.
If it breaks check: backend/app/demo/interview.py and the C13 invariants in the task brief.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import (
    FIXTURE_NOW,
    make_contribution,
    make_interview_step_request,
    make_person,
)
from backend.app.demo.interview import (
    MAX_FOLLOW_UPS,
    InterviewState,
    build_daily_prompt,
    interview_step,
    start_interview,
)

PID = "p_maya"


def _req(action: str, text: str | None = None) -> object:
    return make_interview_step_request(person_id=PID, action=action, answer_text=text)


def test_start_asks_first_opening_question() -> None:
    resp, state = start_interview(PID)
    assert (resp.depth, resp.done, state.topic_index) == (0, False, 0)
    assert resp.question is not None and resp.question.endswith("?")


def test_answer_asks_a_deeper_follow_up_on_same_topic() -> None:
    first, state = start_interview(PID)
    resp, state = interview_step(_req("answer", "FIXTURE: a story"), state)  # type: ignore[arg-type]
    assert resp.depth == 1 and resp.topic == first.topic and not resp.done
    assert resp.question != first.question


def test_skip_moves_to_next_topic_at_depth_zero() -> None:
    first, state = start_interview(PID)
    resp, state = interview_step(_req("skip"), state)  # type: ignore[arg-type]
    assert resp.depth == 0 and resp.topic != first.topic and not resp.done


def test_stop_ends_with_no_question() -> None:
    _, state = start_interview(PID)
    resp, state = interview_step(_req("stop"), state)  # type: ignore[arg-type]
    assert resp.done and resp.question is None and resp.topic is None and state.done


def test_interview_depth_cap() -> None:
    first, state = start_interview(PID)
    depths = [first.depth]
    topics = [first.topic]
    for _ in range(MAX_FOLLOW_UPS):
        resp, state = interview_step(_req("answer", "FIXTURE: more"), state)  # type: ignore[arg-type]
        depths.append(resp.depth)
        topics.append(resp.topic)
    assert depths == [0, 1, 2, 3] and len(set(topics)) == 1
    resp, state = interview_step(_req("answer", "FIXTURE: more"), state)  # type: ignore[arg-type]
    assert resp.depth == 0 and resp.topic != topics[0]


def test_answering_every_question_finishes_after_last_topic() -> None:
    _, state = start_interview(PID)
    steps = 0
    while not state.done:
        resp, state = interview_step(_req("answer", "FIXTURE: x"), state)  # type: ignore[arg-type]
        steps += 1
        assert steps < 100
    assert resp.done and resp.question is None


def test_step_after_done_fails_loudly() -> None:
    _, state = start_interview(PID)
    _, state = interview_step(_req("stop"), state)  # type: ignore[arg-type]
    with pytest.raises(AppError) as exc:
        interview_step(_req("skip"), state)  # type: ignore[arg-type]
    assert exc.value.info.step == "validate_state"


def test_answer_without_text_and_wrong_person_fail_loudly() -> None:
    _, state = start_interview(PID)
    with pytest.raises(AppError) as no_text:
        interview_step(_req("answer", None), state)  # type: ignore[arg-type]
    assert no_text.value.info.step == "validate_request"
    other = make_interview_step_request(person_id="p_other", action="skip", answer_text=None)
    with pytest.raises(AppError) as wrong:
        interview_step(other, state)
    assert wrong.value.info.step == "validate_state"
    with pytest.raises(AppError):
        interview_step(_req("skip"), InterviewState(PID, 99, 0, False))  # type: ignore[arg-type]


def test_daily_prompt_without_own_contributions_has_no_source() -> None:
    card = build_daily_prompt("p_sam", make_person(id=PID, name="FIXTURE: Maya"), [], FIXTURE_NOW)
    assert card.source_context_id is None and card.person_id == PID
    assert card.prompt_text.endswith("?") and "FIXTURE: Maya" in card.prompt_text


def test_daily_prompt_is_deterministic_and_uses_injected_now() -> None:
    person = make_person(id=PID, name="FIXTURE: Maya")
    pool = [make_contribution(id=f"c_{i}", sender_id="p_sam", recipient_id=PID) for i in range(3)]
    a = build_daily_prompt("p_sam", person, pool, FIXTURE_NOW)
    b = build_daily_prompt("p_sam", person, list(reversed(pool)), FIXTURE_NOW)
    assert a == b and a.source_context_id in {"c_0", "c_1", "c_2"}
    later = [
        build_daily_prompt("p_sam", person, pool, FIXTURE_NOW + timedelta(days=d)).source_context_id
        for d in range(3)
    ]
    assert len(set(later)) == 3


def test_daily_prompt_rejects_naive_now_and_self_person() -> None:
    person = make_person(id=PID, name="FIXTURE: Maya")
    with pytest.raises(AppError) as naive:
        build_daily_prompt("p_sam", person, [], FIXTURE_NOW.replace(tzinfo=None))
    assert naive.value.info.step == "validate_now"
    with pytest.raises(AppError) as selfp:
        build_daily_prompt(PID, person, [], FIXTURE_NOW)
    assert selfp.value.info.step == "validate_person"
