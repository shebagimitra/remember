"""
Purpose: The single module that reads environment variables. Exposes one accessor per concern, each returning a frozen config object.
Input: An optional Mapping (env) or None for the live process environment; an optional Path to an env file.
Output: A frozen config model (ModelConfig, LimitConfig, or DbConfig), or a read-only Mapping from snapshot_env.
Called by: C12 startup (snapshot_env, all accessors), C4 (get_db_config), C5 (get_model_config,
    get_model_fallback_name).
Calls: backend.app.contracts.errors (AppError), backend.app.contracts._base (ContractModel, Label),
    backend.app.error_helpers (config_missing_error, validation_error), backend.app.devlog (register_secret),
    pydantic, python-dotenv, Python standard library only.
If it breaks check: docs/build_guide.md section 1.3 for config patterns; ensure env is read only here,
    no values appear in errors, MODEL_API_KEY is registered before validation, and .env.example
    is never modified by C3.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Final

from dotenv import dotenv_values
from pydantic import AfterValidator, SecretStr, StrictBool, StrictInt

from backend.app.contracts._base import ContractModel, Label
from backend.app.devlog import register_secret
from backend.app.error_helpers import config_missing_error, validation_error

COMPONENT: Final[str] = "C3"

MODEL_ENV_KEYS: Final[tuple[str, ...]] = ("MODEL_PROVIDER", "MODEL_NAME", "MODEL_API_KEY")
_FALLBACK_ENV_KEY: Final[str] = "MODEL_FALLBACK_NAME"  # optional, so not part of MODEL_ENV_KEYS
LIMIT_ENV_KEYS: Final[tuple[str, ...]] = ("DEMO_MODE", "DAILY_CALL_CAP", "PER_SESSION_RATE")
DB_ENV_KEYS: Final[tuple[str, ...]] = ("SANDBOX_TTL_HOURS",)

# Regex for a 1-9 digit positive integer
_DIGITS: Final[re.Pattern[str]] = re.compile(r"^[0-9]{1,9}$")


def _validate_positive_int(value: int) -> int:
    """Ensure value is a positive integer (>= 1)."""
    if value < 1:
        raise ValueError("value must be at least 1")
    return value


PositiveInt = Annotated[StrictInt, AfterValidator(_validate_positive_int)]


# Config models - frozen, strict, no extra fields
class ModelConfig(ContractModel):
    """Configuration for the model provider.

    IN: provider (Label), name (Label), api_key (SecretStr).
    OUT: frozen ModelConfig. FAILS-WITH: ValidationError on any invalid field.
    """

    provider: Label
    name: Label
    api_key: SecretStr


class LimitConfig(ContractModel):
    """Configuration for demo limits.

    IN: demo_mode (StrictBool), daily_call_cap (int, ge=1), per_session_rate (int, ge=1).
    OUT: frozen LimitConfig. FAILS-WITH: ValidationError on any invalid field.
    """

    demo_mode: StrictBool
    daily_call_cap: PositiveInt
    per_session_rate: PositiveInt


class DbConfig(ContractModel):
    """Configuration for the sandbox database.

    IN: sandbox_ttl_hours (int, ge=1).
    OUT: frozen DbConfig. FAILS-WITH: ValidationError on any invalid field.
    """

    sandbox_ttl_hours: PositiveInt


def _raw(env: Mapping[str, str], name: str, step: str) -> str:
    """Return the raw string value or raise with the appropriate error."""
    value = env.get(name)
    if value is None:
        raise config_missing_error(COMPONENT, step, f"{name} is missing or blank")
    if not isinstance(value, str):
        raise validation_error(COMPONENT, step, f"{name} must be a string")
    if value.strip() == "":
        raise config_missing_error(COMPONENT, step, f"{name} is missing or blank")
    if "\x00" in value:
        raise validation_error(COMPONENT, step, f"{name} must not contain a NUL character")
    return value


def _positive_int(raw: str, name: str, step: str) -> int:
    """Parse a 1-9 digit positive integer or raise VALIDATION_ERROR."""
    if not _DIGITS.fullmatch(raw):
        raise validation_error(
            COMPONENT,
            step,
            f"{name} must be a whole number from 1 to 999999999",
        )
    value = int(raw)
    if value < 1:
        raise validation_error(
            COMPONENT,
            step,
            f"{name} must be a whole number from 1 to 999999999",
        )
    return value


def _flag(raw: str, name: str, step: str) -> bool:
    """Parse 'true' or 'false' exactly or raise VALIDATION_ERROR."""
    if raw not in ("true", "false"):
        raise validation_error(COMPONENT, step, f"{name} must be exactly 'true' or 'false'")
    return raw == "true"


def snapshot_env(env_file: Path | None = None) -> Mapping[str, str]:
    """Return a read-only mapping with env_file values beneath the process environment.

    IN: env_file (Path | None). None means use the live process environment only.
    OUT: a MappingProxyType (read-only) with file values underneath os.environ values.
    FAILS-WITH:
        - step=snapshot_env, code=VALIDATION_ERROR: env_file is not a Path or None.
        - step=snapshot_env, code=CONFIG_MISSING: path is not an existing file or unreadable.
    """
    if env_file is not None and not isinstance(env_file, Path):
        raise validation_error(
            COMPONENT,
            "snapshot_env",
            "snapshot_env: env_file must be a Path or None",
        )
    merged: dict[str, str] = {}
    if env_file is not None:
        if not env_file.is_file():
            raise config_missing_error(
                COMPONENT,
                "snapshot_env",
                f"env file not found: {env_file}",
            )
        try:
            file_values = dotenv_values(env_file, interpolate=False)
        except (OSError, UnicodeDecodeError):
            raise config_missing_error(
                COMPONENT,
                "snapshot_env",
                f"env file unreadable: {env_file}",
            ) from None
        for key, value in file_values.items():
            # dotenv_values returns None for bare KEY lines (no =), treat as blank
            merged[key] = "" if value is None else value
    # Process environment wins for duplicates
    import os

    merged.update(os.environ)
    return MappingProxyType(merged)


def _resolve_env(env: Mapping[str, str] | None, step: str) -> Mapping[str, str]:
    """Return the env mapping, or os.environ if env is None."""
    if env is None:
        import os

        return MappingProxyType(os.environ)
    if not isinstance(env, Mapping):
        raise validation_error(
            COMPONENT, step, f"{step}: env must be a Mapping or None"
        )
    return env


def get_model_config(env: Mapping[str, str] | None = None) -> ModelConfig:
    """Read MODEL_ENV_KEYS and return a ModelConfig.

    IN: env (Mapping[str, str] | None). None means use the live process environment.
    OUT: a frozen ModelConfig with provider, name, and api_key (SecretStr).
    FAILS-WITH:
        - step=get_model_config, code=VALIDATION_ERROR: env is not a Mapping or None.
        - step=get_model_config, code=CONFIG_MISSING: any required variable is absent or blank.
        - step=get_model_config, code=VALIDATION_ERROR: any value is malformed.
    """
    source = _resolve_env(env, "get_model_config")
    # First read the API key and register it if non-blank (before any validation that could fail)
    raw_key = source.get("MODEL_API_KEY")
    if isinstance(raw_key, str) and raw_key.strip() != "" and "\x00" not in raw_key:
        register_secret(raw_key)
    provider = _raw(source, "MODEL_PROVIDER", "get_model_config")
    name = _raw(source, "MODEL_NAME", "get_model_config")
    api_key = _raw(source, "MODEL_API_KEY", "get_model_config")
    return ModelConfig(provider=provider, name=name, api_key=SecretStr(api_key))


def get_model_fallback_name(env: Mapping[str, str] | None = None) -> str | None:
    """Read the optional MODEL_FALLBACK_NAME: the model used for the retry after a timeout or 5xx.

    IN: env (Mapping[str, str] | None). None means use the live process environment.
    OUT: the fallback model name, or None when the variable is absent or blank.
    FAILS-WITH:
        - step=get_model_fallback_name, code=VALIDATION_ERROR: env is not a Mapping or None, or
          the value is not a string or contains a NUL character.
    """
    step = "get_model_fallback_name"
    source = _resolve_env(env, step)
    value = source.get(_FALLBACK_ENV_KEY)
    if value is None:
        return None
    if not isinstance(value, str):
        raise validation_error(COMPONENT, step, f"{_FALLBACK_ENV_KEY} must be a string")
    if value.strip() == "":
        return None
    if "\x00" in value:
        raise validation_error(
            COMPONENT, step, f"{_FALLBACK_ENV_KEY} must not contain a NUL character"
        )
    return value.strip()


def get_limit_config(env: Mapping[str, str] | None = None) -> LimitConfig:
    """Read LIMIT_ENV_KEYS and return a LimitConfig.

    IN: env (Mapping[str, str] | None). None means use the live process environment.
    OUT: a frozen LimitConfig with demo_mode, daily_call_cap, per_session_rate.
    FAILS-WITH:
        - step=get_limit_config, code=VALIDATION_ERROR: env is not a Mapping or None.
        - step=get_limit_config, code=CONFIG_MISSING: any required variable is absent or blank.
        - step=get_limit_config, code=VALIDATION_ERROR: any value is malformed.
    """
    source = _resolve_env(env, "get_limit_config")
    demo_mode_raw = _raw(source, "DEMO_MODE", "get_limit_config")
    demo_mode = _flag(demo_mode_raw, "DEMO_MODE", "get_limit_config")
    daily_raw = _raw(source, "DAILY_CALL_CAP", "get_limit_config")
    daily_call_cap = _positive_int(daily_raw, "DAILY_CALL_CAP", "get_limit_config")
    per_raw = _raw(source, "PER_SESSION_RATE", "get_limit_config")
    per_session_rate = _positive_int(per_raw, "PER_SESSION_RATE", "get_limit_config")
    return LimitConfig(
        demo_mode=demo_mode,
        daily_call_cap=daily_call_cap,
        per_session_rate=per_session_rate,
    )


def get_db_config(env: Mapping[str, str] | None = None) -> DbConfig:
    """Read DB_ENV_KEYS and return a DbConfig.

    IN: env (Mapping[str, str] | None). None means use the live process environment.
    OUT: a frozen DbConfig with sandbox_ttl_hours.
    FAILS-WITH:
        - step=get_db_config, code=VALIDATION_ERROR: env is not a Mapping or None.
        - step=get_db_config, code=CONFIG_MISSING: SANDBOX_TTL_HOURS is absent or blank.
        - step=get_db_config, code=VALIDATION_ERROR: the value is malformed.
    """
    source = _resolve_env(env, "get_db_config")
    raw = _raw(source, "SANDBOX_TTL_HOURS", "get_db_config")
    return DbConfig(sandbox_ttl_hours=_positive_int(raw, "SANDBOX_TTL_HOURS", "get_db_config"))
