"""C3 property tests: the "always" and "never" rules of config, logging, errors, and the clock.

Purpose: Check with Hypothesis that a blank or missing variable always fails loudly, parsing is
    strict, error messages never hold a value, accessors never see other concerns, the key never
    shows in a config object or a log line, every record is one line, `get_logger` is idempotent,
    and the clock helpers add exactly, never go backwards, and raise only `AppError`.
Input: Generated environments, secrets (`FIXTURE-SECRET-prop-` plus text), log placements, names,
    aware datetimes in fixed offsets, and arbitrary non-datetime objects.
Output: pytest pass/fail results with a shrunk counterexample on failure.
Called by: `python scripts/verify.py --component c03`, `python scripts/verify.py`.
Calls: `backend.app.config`, `backend.app.devlog`, `backend.app.clock`, `backend.app.error_helpers`.
If it breaks check: `.kiro/specs/c3-config-errors-logging-clock/design.md` correctness properties
    1 to 11. Test names carry the spec's `prop_*` names behind pytest's `test_` prefix. Do not edit
    this file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.config/devlog/clock flips once C3 exists; keep lint stable)

from __future__ import annotations

import contextlib
import io
import json
import logging
import re
import string
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.clock import advance_clock, clock_state_from, require_aware_now
from backend.app.config import (
    DB_ENV_KEYS,
    LIMIT_ENV_KEYS,
    MODEL_ENV_KEYS,
    get_db_config,
    get_limit_config,
    get_model_config,
)
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import ClockState
from backend.app.contracts.vocab import ErrorCode
from backend.app.devlog import REDACTED, get_logger, log_app_error, register_secret
from backend.app.error_helpers import config_missing_error, validation_error

PROP = settings(max_examples=100, deadline=None)

VALID_ENV: dict[str, str] = {
    "MODEL_PROVIDER": "FIXTURE-provider",
    "MODEL_NAME": "FIXTURE-model",
    "MODEL_API_KEY": "FIXTURE-NOT-A-REAL-KEY-prop-base",
    "DEMO_MODE": "false",
    "DAILY_CALL_CAP": "7351",
    "PER_SESSION_RATE": "4817",
    "SANDBOX_TTL_HOURS": "9263",
}
ACCESSORS: dict[str, tuple[Callable[[Any], Any], tuple[str, ...]]] = {
    "get_model_config": (get_model_config, MODEL_ENV_KEYS),
    "get_limit_config": (get_limit_config, LIMIT_ENV_KEYS),
    "get_db_config": (get_db_config, DB_ENV_KEYS),
}
ALL_VARS = [(acc, var) for acc, (_, keys) in ACCESSORS.items() for var in keys]
INT_VARS = [(a, v) for a, v in ALL_VARS if v in {"DAILY_CALL_CAP", "PER_SESSION_RATE", "SANDBOX_TTL_HOURS"}]
STRING_VARS = [(a, v) for a, v in ALL_VARS if v.startswith("MODEL_")]
ABSENT = object()


def _env(changes: dict[str, Any]) -> dict[str, Any]:
    env: dict[str, Any] = dict(VALID_ENV)
    for name, value in changes.items():
        if value is ABSENT:
            env.pop(name, None)
        else:
            env[name] = value
    return env


def _outcome(accessor: str, env: Any) -> AppError | object:
    try:
        return ACCESSORS[accessor][0](env)
    except AppError as err:
        return err


def _is(result: object, code: ErrorCode, accessor: str) -> bool:
    return (
        isinstance(result, AppError)
        and (result.component, result.step, result.code, result.retryable) == ("C3", accessor, code, False)
    )


# ------------------------------------------------------------------ config


BLANKS = st.one_of(
    st.just(ABSENT),
    st.none(),
    st.text(alphabet=" \t\n\r\x0b\x0c\u00a0\u2003\u3000", max_size=8),
)


@PROP
@given(target=st.sampled_from(ALL_VARS), blank=BLANKS)
def test_prop_blank_or_missing_env_raises_config_missing(target: tuple[str, str], blank: Any) -> None:
    accessor, var = target
    result = _outcome(accessor, _env({var: blank}))
    assert _is(result, ErrorCode.CONFIG_MISSING, accessor)
    assert isinstance(result, AppError) and var in result.message_dev


INT_TEXT = st.one_of(
    st.from_regex(r"[0-9]{1,12}", fullmatch=True),
    st.text(alphabet="0123456789 +-._eE\t\u0663\uff11", max_size=12),
)


@PROP
@given(target=st.sampled_from(INT_VARS), text=INT_TEXT)
def test_prop_integer_parsing_is_strict(target: tuple[str, str], text: str) -> None:
    accessor, var = target
    result = _outcome(accessor, _env({var: text}))
    if text.strip() == "":
        assert _is(result, ErrorCode.CONFIG_MISSING, accessor)
    elif re.fullmatch(r"[0-9]{1,9}", text) and int(text) >= 1:
        field = {"DAILY_CALL_CAP": "daily_call_cap", "PER_SESSION_RATE": "per_session_rate"}.get(
            var, "sandbox_ttl_hours"
        )
        assert getattr(result, field) == int(text)
    else:
        assert _is(result, ErrorCode.VALIDATION_ERROR, accessor)


FLAG_TEXT = st.one_of(st.sampled_from(["true", "false"]), st.text(alphabet="truefalsTRUEFALS1 \n", max_size=8))


@PROP
@given(text=FLAG_TEXT)
def test_prop_flag_parsing_is_exact(text: str) -> None:
    result = _outcome("get_limit_config", _env({"DEMO_MODE": text}))
    if text.strip() == "":
        assert _is(result, ErrorCode.CONFIG_MISSING, "get_limit_config")
    elif text in ("true", "false"):
        assert result.demo_mode is (text == "true")  # type: ignore[attr-defined]
    else:
        assert _is(result, ErrorCode.VALIDATION_ERROR, "get_limit_config")


@PROP
@given(
    target=st.sampled_from([*INT_VARS, ("get_limit_config", "DEMO_MODE")]),
    tail=st.text(alphabet=string.ascii_letters + string.digits, min_size=3, max_size=20),
)
def test_prop_error_messages_never_contain_the_value(target: tuple[str, str], tail: str) -> None:
    accessor, var = target
    value = f"FIXTURE-{tail}"
    result = _outcome(accessor, _env({var: value}))
    assert _is(result, ErrorCode.VALIDATION_ERROR, accessor)
    assert isinstance(result, AppError)
    assert value not in f"{result.message_dev}\n{result}\n{result!r}"
    nul_value = f"FIXTURE-{tail}\x00"
    for string_var in STRING_VARS:
        blob = _outcome(string_var[0], _env({string_var[1]: nul_value}))
        assert isinstance(blob, AppError) and nul_value not in f"{blob.message_dev}{blob}"


GARBAGE = st.one_of(st.just(ABSENT), st.none(), st.text(max_size=10), st.integers())


@PROP
@given(accessor=st.sampled_from(sorted(ACCESSORS)), junk=st.lists(GARBAGE, min_size=7, max_size=7))
def test_prop_accessors_ignore_other_concerns(accessor: str, junk: list[Any]) -> None:
    own = ACCESSORS[accessor][1]
    others = [k for k in VALID_ENV if k not in own]
    env = _env(dict(zip(others, junk, strict=False)))
    assert ACCESSORS[accessor][0](env) == ACCESSORS[accessor][0](VALID_ENV)


@PROP
@given(
    accessor=st.sampled_from(sorted(ACCESSORS)),
    values=st.lists(
        st.one_of(st.none(), st.text(max_size=12), st.integers(), st.binary(max_size=4), st.booleans(),
                  st.lists(st.text(max_size=3), max_size=2), st.floats()),
        min_size=7,
        max_size=7,
    ),
)  # fmt: skip
def test_prop_config_accessors_raise_only_app_error(accessor: str, values: list[Any]) -> None:
    env = dict(zip(VALID_ENV, values, strict=True))
    key = env["MODEL_API_KEY"]
    if isinstance(key, str) and key.strip():  # a non-blank key is registered process-wide: keep it namespaced
        env["MODEL_API_KEY"] = f"FIXTURE-NOT-A-REAL-KEY-prop-{key}"
    with contextlib.suppress(AppError):
        ACCESSORS[accessor][0](env)


@PROP
@given(tail=st.text(alphabet=string.ascii_letters + string.digits, min_size=1, max_size=30))
def test_prop_model_config_never_shows_the_key(tail: str) -> None:
    key = f"FIXTURE-NOT-A-REAL-KEY-prop-{tail}"
    cfg = get_model_config(_env({"MODEL_API_KEY": key}))
    assert cfg.api_key.get_secret_value() == key
    shown = [repr(cfg), str(cfg), str(cfg.model_dump()), cfg.model_dump_json(), repr(cfg.api_key)]
    assert [s for s in shown if key in s] == []


# ------------------------------------------------------------------ logging


class _Shown:
    def __init__(self, text: str) -> None:
        self.text = text

    def __str__(self) -> str:
        return self.text


def _raise_and_log(log: logging.Logger, text: str) -> None:
    try:
        raise ValueError(f"FIXTURE: failed with {text}")
    except ValueError:
        log.exception("FIXTURE: caught")


def _app_error(log: logging.Logger, text: str) -> None:
    err = AppError(
        component="C5", step="s", code=ErrorCode.VALIDATION_ERROR,
        message_dev=f"FIXTURE: {text}", retryable=False,
    )  # fmt: skip
    log_app_error(log, err)


ROUTES: dict[str, Callable[[logging.Logger, str], None]] = {
    "event": lambda log, s: log.info(f"FIXTURE: {s}"),
    "arg": lambda log, s: log.info("FIXTURE: %s", s),
    "named arg": lambda log, s: log.info("FIXTURE: %(k)s", {"k": s}),
    "field value": lambda log, s: log.info("FIXTURE: e", extra={"fields": {"note": f"FIXTURE: {s}"}}),
    "field name": lambda log, s: log.info("FIXTURE: e", extra={"fields": {s: "FIXTURE: v"}}),
    "nested": lambda log, s: log.info("FIXTURE: e", extra={"fields": {"a": [{"b": (s,)}]}}),
    "object": lambda log, s: log.info("FIXTURE: e", extra={"fields": {"o": _Shown(s)}}),
    "exception": _raise_and_log,
    "app error": _app_error,
    "bad format": lambda log, s: log.info("FIXTURE: %s %s", s),
}
SECRET_TEXT = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), max_size=12
)


def _walk(obj: object) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for k, v in obj.items() for s in (*_walk(k), *_walk(v))]
    if isinstance(obj, list):
        return [s for item in obj for s in _walk(item)]
    return []


@PROP
@given(text=SECRET_TEXT, routes=st.lists(st.sampled_from(sorted(ROUTES)), min_size=1, max_size=5))
def test_prop_logs_never_contain_registered_secret(text: str, routes: list[str]) -> None:
    secret = f"FIXTURE-SECRET-prop-{text}"
    register_secret(secret)
    log = get_logger("C7")
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        for route in routes:
            ROUTES[route](log, secret)
    raw = buf.getvalue()
    lines = raw.split("\n")
    assert lines.pop() == "", "output must end with a newline"
    assert len(lines) == len(routes), "every record is exactly one line"
    for route, line in zip(routes, lines, strict=True):
        assert secret not in line
        if route != "bad format":  # the unformattable-record line is fixed text, not required to be JSON
            parsed = json.loads(line)
            assert isinstance(parsed, dict)
            assert not [s for s in _walk(parsed) if secret in s]


SENSITIVE_WORDS = ["api_key", "apikey", "secret", "password", "authorization", "credential", "token"]
SENSITIVE_NAME = st.builds(
    lambda pre, word, post, shape: shape(f"{pre}{word}{post}"),
    st.text(alphabet=string.ascii_letters + "_", max_size=4),
    st.sampled_from(SENSITIVE_WORDS),
    st.text(alphabet=string.ascii_letters + "_", max_size=4),
    st.sampled_from([str.lower, str.upper, str.title]),
)


@PROP
@given(name=SENSITIVE_NAME, value=st.one_of(st.text(max_size=10), st.integers(), st.lists(st.text(max_size=3), max_size=2)))
def test_prop_sensitive_field_names_always_have_their_value_replaced(name: str, value: Any) -> None:
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        get_logger("C7").info("FIXTURE: e", extra={"fields": {name: value, "note": "FIXTURE: kept"}})
    parsed = json.loads(buf.getvalue())
    assert parsed["fields"] == {name: REDACTED, "note": "FIXTURE: kept"}


@PROP
@given(names=st.lists(st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,31}", fullmatch=True), min_size=1, max_size=8))
def test_prop_get_logger_installs_exactly_one_handler(names: list[str]) -> None:
    for name in names:
        assert get_logger(name).name == f"remember.{name}"
    root = logging.getLogger("remember")
    assert len(root.handlers) == 1
    assert root.propagate is False


# ------------------------------------------------------------------ typed errors


LABEL = st.text(alphabet=string.ascii_letters + string.digits + " .,-_", min_size=1, max_size=40).map(
    lambda t: f"FIXTURE: {t}"
)
ID = st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,12}", fullmatch=True)


@PROP
@given(component=ID, step=ID, message=LABEL)
def test_prop_helpers_return_unchanged_typed_errors(component: str, step: str, message: str) -> None:
    for helper, code in ((validation_error, ErrorCode.VALIDATION_ERROR), (config_missing_error, ErrorCode.CONFIG_MISSING)):
        err = helper(component, step, message)
        assert isinstance(err, AppError)
        assert (err.component, err.step, err.message_dev, err.code, err.retryable) == (
            component, step, message, code, False,
        )  # fmt: skip


# ------------------------------------------------------------------ clock

OFFSET = st.integers(min_value=-1439, max_value=1439).map(lambda m: timezone(timedelta(minutes=m)))
AWARE = st.datetimes(min_value=datetime(1900, 1, 1), max_value=datetime(2100, 1, 1), timezones=OFFSET)
NAIVE = st.datetimes(min_value=datetime(1900, 1, 1), max_value=datetime(2100, 1, 1))
FORWARD = st.timedeltas(min_value=timedelta(0), max_value=timedelta(days=40_000))
BACKWARD = st.timedeltas(min_value=timedelta(days=-40_000), max_value=timedelta(microseconds=-1))
NOT_A_DATETIME = st.one_of(
    st.none(), st.booleans(), st.integers(), st.floats(), st.text(max_size=12), st.binary(max_size=4),
    st.lists(st.integers(), max_size=2), st.dates(), st.timedeltas(),
)  # fmt: skip
NOT_A_TIMEDELTA = st.one_of(
    st.none(), st.booleans(), st.integers(), st.floats(), st.text(max_size=12), st.dates(), AWARE
)


@PROP
@given(now=AWARE, delta=FORWARD)
def test_prop_advance_clock_adds_exact_delta(now: datetime, delta: timedelta) -> None:
    state = ClockState(now=now)
    moved = advance_clock(state, delta)
    assert isinstance(moved, ClockState)
    assert moved.now == now + delta
    assert moved.now.utcoffset() == now.utcoffset()
    assert state.now == now and state.now.utcoffset() == now.utcoffset()


@PROP
@given(now=AWARE, delta=BACKWARD)
def test_prop_advance_clock_never_goes_backwards(now: datetime, delta: timedelta) -> None:
    try:
        advance_clock(ClockState(now=now), delta)
    except AppError as err:
        assert (err.component, err.step, err.code, err.retryable) == (
            "C3", "validate_delta", ErrorCode.VALIDATION_ERROR, False,
        )  # fmt: skip
    else:
        raise AssertionError("a negative delta was accepted")


@PROP
@given(now=AWARE)
def test_prop_aware_now_passes_through_and_naive_never_does(now: datetime) -> None:
    assert require_aware_now(now, component="C2") is now
    assert clock_state_from(now).now == now


@PROP
@given(now=NAIVE)
def test_prop_naive_now_is_always_rejected(now: datetime) -> None:
    for call in (lambda: require_aware_now(now, component="C2"), lambda: clock_state_from(now)):
        try:
            call()
        except AppError as err:
            assert err.code is ErrorCode.VALIDATION_ERROR and err.retryable is False
        else:
            raise AssertionError("a naive datetime was accepted")


@PROP
@given(bad=NOT_A_DATETIME, state=NOT_A_DATETIME, delta=NOT_A_TIMEDELTA)
def test_prop_clock_helpers_raise_only_app_error_on_bad_arguments(bad: Any, state: Any, delta: Any) -> None:
    expected = [
        (lambda: require_aware_now(bad, component="C2"), "validate_now"),
        (lambda: clock_state_from(bad), "validate_now"),
        (lambda: advance_clock(state, timedelta(hours=1)), "validate_state"),
        (lambda: advance_clock(ClockState(now=datetime(2025, 1, 1, tzinfo=UTC)), delta), "validate_delta"),
    ]
    for call, step in expected:
        try:
            call()
        except AppError as err:
            assert (err.step, err.code, err.retryable) == (step, ErrorCode.VALIDATION_ERROR, False)
        else:
            raise AssertionError(f"{step}: bad argument accepted")
