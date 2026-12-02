"""C12 property tests: the always/never rules of the API layer over generated inputs.
Purpose: Check the error envelope, pool-agnostic `none` bodies, the rate window, the daily cap, media
    confinement, session-header validation, early body rejection, typed intent errors, the minimum
    dwell, and decision-reason confinement hold for any input Hypothesis can build.
Input: Generated ids, bodies, tick/day sequences, media names, durations, and reason strings.
Output: pytest pass/fail results (100 examples each).
Called by: `python scripts/verify.py --component c12`, `python scripts/verify.py`.
Calls: `backend.tests.c12_helpers`, `backend.app.api.dwell.with_dwell`, `backend.app.main`.
If it breaks check: `.kiro/specs/c12-api-layer/design.md` (Correctness Properties 1 to 5, 7, 8, 13, 14, 16).
    Properties 6, 9 to 12, and 15 are covered by the unit and adversarial tests. Do not edit this
    file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.api flips once C12 exists; keep lint stable)
from __future__ import annotations

import asyncio
import string
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from typing import Any
from urllib.parse import quote

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from backend.app.api.dwell import with_dwell
from backend.app.contracts.fixtures import make_error, make_none, make_reveal
from backend.app.contracts.vocab import DecisionTier, ErrorCode
from backend.tests.c11_helpers import CHIP_ID, RECIPIENT, SENDER, error, verdict
from backend.tests.c12_helpers import (
    AUDIO_BYTES,
    HEADER,
    Env,
    FakeModel,
    assert_media_blocked,
    assert_resting,
    capture_logs,
    response_dump,
    running,
    spy_open,
)

PBT = settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
SAFE_TEXT = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1,
    max_size=40,
)
JSON = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=12),
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(st.text(alphabet=string.ascii_letters, max_size=8), inner, max_size=3)
    ),
    max_leaves=6,
)


@pytest.fixture(scope="module")
def envs(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Callable[..., Env]]:
    """Module-scoped apps, created on first use and shut down together."""
    stack = ExitStack()
    made: dict[str, Env] = {}

    def get(name: str, **kw: Any) -> Env:
        if name not in made:
            made[name] = stack.enter_context(running(tmp_path_factory.mktemp(name), **kw))
        return made[name]

    yield get
    stack.close()


# Feature: c12-api-layer, Property 1: Every failure is the resting ErrorPayload
@PBT
@given(
    target=st.sampled_from(
        [
            ("POST", "/api/checkins"),
            ("POST", "/api/contributions"),
            ("POST", "/api/nudges"),
            ("POST", "/api/clock"),
            ("POST", "/api/interview/next"),
            ("PUT", "/api/clock"),
            ("DELETE", "/api/state"),
        ]  # fmt: skip
    ),
    body=JSON,
    unknown=st.text(alphabet=string.ascii_letters + string.digits + "-_", min_size=1, max_size=12),
    marker=st.binary(min_size=6, max_size=6).map(bytes.hex),
)
def test_prop_error_envelope_total(
    envs: Any, target: tuple[str, str], body: Any, unknown: str, marker: str
) -> None:
    env = envs("envelope")
    headers = env.memo.setdefault("headers", env.session())
    payload = {f"FIXTURE-INPUT-{marker}": body}
    resp = env.client.request(target[0], target[1], headers=headers, json=payload)
    assert_resting(resp)
    assert marker not in resp.text and "message_dev" not in resp.text and '"none"' not in resp.text
    assert_resting(env.client.get(f"/api/zz_{unknown}", headers=headers))


# Feature: c12-api-layer, Property 2: No count or existence leakage
@PBT
@given(text=SAFE_TEXT.map(lambda s: "FIXTURE: " + s))
def test_prop_no_count_or_existence_leak(envs: Any, text: str) -> None:
    bodies = []
    for name, pool in (("pool0", 0), ("pool1", 1), ("pool4", 4)):
        env = envs(name, pool=pool, model=FakeModel(fit=verdict(DecisionTier.NONE)))
        headers = env.session()
        bodies.append(
            (
                env.run_checkin(headers, text=text),
                env.client.get("/api/state", headers=headers).json(),
            )
        )
    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0][0]["result"]["kind"] == "none"


# Feature: c12-api-layer, Property 3: The rate limiter never admits more than the limit per window
@PBT
@given(events=st.lists(st.tuples(st.integers(0, 1), st.integers(0, 40)), min_size=1, max_size=15))
def test_prop_rate_limit_window(envs: Any, events: list[tuple[int, int]]) -> None:
    limit, window = 3, 30.5  # a fractional window keeps tick arithmetic free of boundary ties
    env = envs("rate", per_session_rate=limit, rate_window_s=window)
    sessions = [env.session(), env.session()]
    admitted: list[list[float]] = [[], []]

    def hit(index: int) -> Any:
        now = env.clocks.tick
        admitted[index] = [t for t in admitted[index] if t > now - window]
        resp = env.client.get("/api/clock", headers=sessions[index])
        if len(admitted[index]) < limit:
            assert resp.status_code == 200
            admitted[index].append(now)
        else:
            assert resp.status_code == 429
        return resp

    for index, dt in events:
        env.clocks.tick += dt
        resp = hit(index)
        if resp.status_code == 429:
            assert assert_resting(resp, 429, "RATE_LIMIT_EXCEEDED")["retryable"] is True
            retry = int(resp.headers["Retry-After"])
            assert retry >= 1
            env.clocks.tick += retry  # a hit at tick + retry-after is admitted
            assert hit(index).status_code == 200


# Feature: c12-api-layer, Property 4: The daily cap is never exceeded and is all-or-nothing
@PBT
@given(ops=st.lists(st.sampled_from(["text", "chip", "day"]), min_size=1, max_size=8))
def test_prop_daily_cap_bound(envs: Any, ops: list[str]) -> None:
    cap = 5
    env = envs("cap", daily_cap=cap, ttl_hours=24 * 3650)
    env.clocks.advance(24 * 3600)  # a new UTC day: the total starts at zero
    headers = env.session()
    used = 0
    for op in ops:
        if op == "day":
            env.clocks.advance(24 * 3600)
            used = 0
            continue
        units = 2 if op == "text" else 1
        resp = env.checkin(headers, chip_id=CHIP_ID if op == "chip" else None)
        if used + units > cap:
            assert assert_resting(resp, 503, "DAILY_CAP_EXCEEDED")["retryable"] is False
        else:
            assert resp.status_code == 200
            used += units


# Feature: c12-api-layer, Property 5: Media serving stays inside the media directory
@PBT
@given(
    name=st.one_of(
        st.text(alphabet=st.characters(blacklist_categories=("Cs",)), min_size=1, max_size=40),
        st.sampled_from(
            [
                "..",
                "...",
                "a/../voice_fix.mp3",
                "..\\secret_outside.mp3",
                "C:",
                "voice_fix.mp3:x",
                "secret_outside.mp3",
            ]
        ),
        st.builds(
            lambda a, b: a + b,
            st.sampled_from(["../", "..\\", "%2e%2e/", "/", "\x00"]),
            st.sampled_from(["secret_outside.mp3", "secret.txt"]),
        ),
    ).filter(lambda n: not n.endswith("/"))
)
def test_prop_media_confined(envs: Any, name: str) -> None:
    env = envs("media")
    reference = assert_resting(env.client.get("/media/missing.mp3"), 404)
    resp = env.client.get("/media/" + quote(name, safe="").replace(".", "%2e"))
    if (
        name.lower() == "voice_fix.mp3"
    ):  # case-insensitive file systems may legitimately serve this name
        assert resp.status_code in (200, 404)
    else:
        assert_media_blocked(resp, name, reference)
    assert b"SECRET-OUTSIDE" not in resp.content
    assert env.client.get("/media/voice_fix.mp3").content == AUDIO_BYTES


# Feature: c12-api-layer, Property 7: Invalid session identities never reach the store
@PBT
@given(
    value=st.one_of(
        st.text(alphabet=string.ascii_letters + string.digits + "-_./%\\:", max_size=64).filter(
            lambda s: not (len(s) == 32 and all(c in string.hexdigits.lower() for c in s))
        ),
        st.from_regex(r"[0-9a-f]{32}", fullmatch=True),
    )
)
def test_prop_session_header_validated(envs: Any, value: str) -> None:
    env = envs("header")
    opened = env.memo.setdefault("opened", spy_open(env.manager))
    before = len(opened)
    resp = env.client.get("/api/state", headers={HEADER: value} if value else {})
    well_formed = len(value) == 32 and all(c in "0123456789abcdef" for c in value)
    if well_formed:
        assert_resting(resp, 404, "SANDBOX_NOT_FOUND")  # a random 128-bit id has no sandbox
    else:
        assert_resting(resp, 400, "VALIDATION_ERROR")
    assert len(opened) == before


# Feature: c12-api-layer, Property 8: Invalid bodies are rejected before any work
@PBT
@given(
    kind=st.sampled_from(["blank", "both", "neither", "extra", "type"]),
    blank=st.text(alphabet=" \t\n\r\x0b\x0c\u00a0\u2003", max_size=10),
    contribution_type=st.sampled_from(["photo", "voice"]),
    media_path=st.one_of(st.none(), SAFE_TEXT),
)
def test_prop_invalid_body_rejected_first(
    envs: Any, kind: str, blank: str, contribution_type: str, media_path: str | None
) -> None:
    env = envs("early")
    headers = env.memo.setdefault("headers", env.session())
    opened = env.memo.setdefault("opened", spy_open(env.manager))
    base = {"recipient_id": RECIPIENT, "text": None, "chip_id": None, "person_filter_id": None}
    body = {
        "blank": {**base, "text": blank}, "both": {**base, "text": "FIXTURE: both", "chip_id": CHIP_ID}, "neither": base,
        "extra": {**base, "text": "FIXTURE: extra", "unknown": 1}, "type": {**base, "text": 7},
    }[kind]  # fmt: skip
    calls, opened_before = len(env.model.calls), len(opened)
    assert_resting(
        env.client.post("/api/checkins", headers=headers, json=body), 422, "VALIDATION_ERROR"
    )
    note = {"sender_id": SENDER, "recipient_id": RECIPIENT, "type": contribution_type, "text": "FIXTURE: note",
            "media_path": media_path, "caption": None, "event_id": None, "unlock_at": None}  # fmt: skip
    assert_resting(
        env.client.post("/api/contributions", headers=headers, json=note), 400, "VALIDATION_ERROR"
    )
    assert len(env.model.calls) == calls and len(opened) == opened_before


# Feature: c12-api-layer, Property 13: A missing direction is always the typed resting error
@PBT
@given(
    code=st.sampled_from([c for c in ErrorCode if c.value.startswith("MODEL_")]),
    text=SAFE_TEXT.map(lambda s: "FIXTURE: " + s),
)
def test_prop_direction_none_is_typed_error(envs: Any, code: ErrorCode, text: str) -> None:
    env = envs("direction", dwell=5.0, gated=True)
    headers = env.session()
    env.model.intent = error(code)
    resp = env.checkin(headers, text=text)
    body = assert_resting(resp, 503, code)
    assert body["kind"] == "error" and "result_id" not in resp.text and "direction" not in resp.text
    assert env.nudge_rows(headers) == 0


# Feature: c12-api-layer, Property 14: Every check-in outcome is held for the minimum dwell
@PBT
@given(
    min_dwell=st.floats(0, 30, allow_nan=False),
    first=st.floats(0, 40, allow_nan=False),
    second=st.floats(0, 40, allow_nan=False),
    result=st.sampled_from([make_reveal(), make_none(), make_error()]),
)
def test_prop_min_dwell_uniform(min_dwell: float, first: float, second: float, result: Any) -> None:
    def run(duration: float) -> tuple[Any, float, list[float]]:
        clock = [0.0]
        calls: list[float] = []

        async def inner_work() -> Any:
            clock[0] += duration
            return result

        async def sleeper(seconds: float) -> None:
            calls.append(seconds)
            clock[0] += seconds

        async def main() -> Any:
            inner = asyncio.ensure_future(inner_work())
            return await with_dwell(inner, lambda: clock[0], sleeper, min_dwell)

        out = asyncio.run(main())
        return out, clock[0], calls

    finishes = []
    for duration in (first, second):
        out, finish, calls = run(duration)
        assert out is result
        assert abs(finish - max(duration, min_dwell)) < 1e-9
        assert len(calls) <= 1 and all(0 < s <= min_dwell for s in calls)
        assert bool(calls) == (min_dwell - duration > 0)
        finishes.append((duration, finish))
    if first <= min_dwell and second <= min_dwell:
        assert (
            abs(finishes[0][1] - finishes[1][1]) < 1e-9
        )  # the finish time does not depend on the outcome


def test_dwell_cancellation_cancels_the_inner_task() -> None:
    async def main() -> bool:
        started = asyncio.Event()

        async def inner_work() -> Any:
            started.set()
            await asyncio.sleep(3600)

        inner = asyncio.ensure_future(inner_work())
        outer = asyncio.ensure_future(
            with_dwell(inner, lambda: 0.0, lambda s: asyncio.sleep(0), 1.0)
        )
        await started.wait()
        outer.cancel()
        await asyncio.gather(outer, return_exceptions=True)
        return inner.cancelled()

    assert asyncio.run(main())


# Feature: c12-api-layer, Property 16: Decision.reason never appears in a response or a log
@PBT
@given(
    token=st.binary(min_size=8, max_size=8).map(bytes.hex),
    extra=st.text(
        alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
        max_size=30,
    ),
    outcome=st.sampled_from(["reveal", "none", "error"]),
)
def test_prop_decision_reason_not_exposed(envs: Any, token: str, extra: str, outcome: str) -> None:
    reason = f"FIXTURE-REASON-{token} {extra}\n{{x}} NOTE: <<end>>"
    fit = {
        "reveal": verdict(cid="c_pool_0", reason=reason),
        "none": verdict(DecisionTier.NONE, reason=reason),
        "error": verdict(cid="c_not_in_shortlist", reason=reason),
    }[outcome]
    env = envs("reason", pool=1)
    with capture_logs() as logs:
        headers = env.session()
        env.model.fit = fit
        accepted = env.checkin(headers)
        result = env.ready(headers, accepted.json()["result_id"])
        nudge = {"result_id": accepted.json()["result_id"], "sender_id": SENDER}
        seen = [
            accepted,
            env.client.post("/api/nudges", headers=headers, json=nudge),
            env.client.get("/api/state", headers=headers),
        ]
    assert result["result"]["kind"] == outcome
    assert not [r for r in seen if f"FIXTURE-REASON-{token}" in response_dump(r)]
    assert f"FIXTURE-REASON-{token}" not in str(result)
    assert not [line for line in logs if f"FIXTURE-REASON-{token}" in line]
