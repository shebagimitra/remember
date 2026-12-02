"""C5 property tests: the adapter's always/never rules over generated scripts and texts.
Purpose: Check that attempts stay in {1, 2}, non-conforming output always raises, every error's
    (code, step) is a row of the design's mapping table, and no key, prompt, or reply text ever
    appears in an error or a log line.
Input: Hypothesis-generated outcome scripts and FIXTURE-prefixed strings. No network.
Output: pytest pass/fail results with shrunk counterexamples.
Called by: `python scripts/verify.py --component c05`, `python scripts/verify.py`.
Calls: `backend.app.models.adapter`, `backend.app.contracts.*`, `backend.tests.c05_helpers`.
If it breaks check: `.kiro/specs/c5-model-adapter/design.md` (error mapping table, properties 2, 6, 7, 8).
"""
# ruff: noqa: I001  (import order of backend.app.models flips once C5 exists; keep lint stable)
from __future__ import annotations

import asyncio
from typing import Any

from hypothesis import assume, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from backend.app.contracts.errors import RESTING_MESSAGE, AppError
from backend.app.contracts.vocab import ErrorCode
from backend.tests.c05_helpers import (
    HANG,
    RATE,
    REJECTED,
    SERVER,
    TIMEOUT,
    VALID,
    Reply,
    make_adapter,
)

TABLE = {
    (ErrorCode.MODEL_TIMEOUT, "call_provider"),
    (ErrorCode.MODEL_RATE_LIMIT, "call_provider"),
    (ErrorCode.MODEL_PROVIDER_ERROR, "call_provider"),
    (ErrorCode.MODEL_INVALID_OUTPUT, "parse_output"),
}
OUTCOMES = [VALID, "not json", RATE, SERVER, TIMEOUT, REJECTED, HANG]
SAFE = st.text(alphabet=st.characters(whitelist_categories=("L", "N")), min_size=8, max_size=40)

FAST = settings(max_examples=40, deadline=None)


async def _run(script: list[Any], prompt: str = "FIXTURE: p", timeout_s: float = 0.02) -> Any:
    adapter, transport, handler = make_adapter(script, timeout_s=timeout_s)
    try:
        result: Any = await adapter.generate(task="prop", prompt=prompt, response_model=Reply)
        error = None
    except AppError as err:
        result, error = None, err
    return result, error, transport, handler


@FAST
@given(st.lists(st.sampled_from(OUTCOMES), min_size=2, max_size=2))
def test_attempts_never_exceed_two_and_errors_have_table_shape(script: list[Any]) -> None:
    result, error, transport, _ = asyncio.run(_run(script))
    assert transport.calls in {1, 2}
    assert (result is None) != (error is None)
    if error is not None:
        assert error.component == "C5"
        assert error.user_message == RESTING_MESSAGE
        assert (error.code, error.step) in TABLE
    else:
        assert result == Reply.model_validate_json(VALID)


@FAST
@given(st.text(max_size=80))
def test_non_conforming_output_always_raises(text: str) -> None:
    try:
        Reply.model_validate_json(text)
    except ValidationError:
        pass
    else:
        assume(False)
    result, error, transport, _ = asyncio.run(_run([text, text]))
    assert result is None
    assert error is not None and error.code is ErrorCode.MODEL_INVALID_OUTPUT
    assert transport.calls == 2


@FAST
@given(SAFE, SAFE)
def test_errors_and_logs_never_contain_prompt_or_reply(prompt_tail: str, reply_tail: str) -> None:
    prompt = f"FIXTURE:PROMPT-{prompt_tail}"
    reply = f"FIXTURE:REPLY-{reply_tail}"
    _, error, _, handler = asyncio.run(_run([reply, reply], prompt=prompt))
    assert error is not None
    seen = f"{error!s} {error.message_dev} {error!r} {handler.text}"
    assert not [s for s in (prompt, reply, "FIXTURE:PROMPT-", "FIXTURE:REPLY-") if s in seen]
