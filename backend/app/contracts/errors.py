"""
Purpose: Typed application error and the fixed user-facing resting message.
Input: component, step, code, message_dev, and retryable keyword arguments from a failing step.
Output: AppError (an Exception wrapping a validated ErrorInfo) and the RESTING_MESSAGE constant.
Called by: C3, C5, C6, C8, C10, C12 (raise); C11, C12 (catch); decision.error_payload_from.
Calls: _base, vocab, pydantic.
If it breaks check: ErrorInfo field rules, then docs/build_guide.md section 1.2. message_dev is
    for developer logs only and must never reach a response.
"""

from typing import Final, Literal

from pydantic import StrictBool

from ._base import ContractModel, Id, Label
from .vocab import ErrorCode

RestingMessage = Literal["The demo is resting right now. Please try again in a moment."]
RESTING_MESSAGE: Final[RestingMessage] = (
    "The demo is resting right now. Please try again in a moment."
)


class ErrorInfo(ContractModel):
    """Validated payload of an AppError.

    IN: component, step, code, message_dev, user_message, retryable.
    OUT: frozen ErrorInfo. FAILS-WITH: ValidationError on blank or spaced component or step,
    an unknown code, or any user_message other than RESTING_MESSAGE.
    """

    component: Id
    step: Id
    code: ErrorCode
    message_dev: Label
    user_message: RestingMessage = RESTING_MESSAGE
    retryable: StrictBool


class AppError(Exception):
    """The one error type components raise; the user always sees RESTING_MESSAGE.

    IN: keyword-only component, step, code, message_dev, retryable.
    OUT: an exception whose str() is "[component:step] CODE: message_dev".
    FAILS-WITH: pydantic.ValidationError at construction (a programmer error).
    """

    def __init__(
        self,
        *,
        component: str,
        step: str,
        code: ErrorCode,
        message_dev: str,
        retryable: bool,
    ) -> None:
        info = ErrorInfo.model_validate(
            {
                "component": component,
                "step": step,
                "code": code,
                "message_dev": message_dev,
                "retryable": retryable,
            }
        )
        super().__init__(f"[{info.component}:{info.step}] {info.code.value}: {info.message_dev}")
        self._info = info

    @property
    def info(self) -> ErrorInfo:
        return self._info

    @property
    def component(self) -> str:
        return self._info.component

    @property
    def step(self) -> str:
        return self._info.step

    @property
    def code(self) -> ErrorCode:
        return self._info.code

    @property
    def message_dev(self) -> str:
        return self._info.message_dev

    @property
    def user_message(self) -> RestingMessage:
        return self._info.user_message

    @property
    def retryable(self) -> bool:
        return self._info.retryable
