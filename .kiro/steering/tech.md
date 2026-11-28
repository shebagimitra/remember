---
inclusion: always
---
# Tech Stack & Commands

## Stack
- **Backend & harness:** Python, FastAPI (async), Pydantic v2 (`extra="forbid"`), SQLite (per-visitor sandbox), `pytest`, `Hypothesis`.
- **Frontend:** React, TypeScript, Vite, UI SDK (thin display/interaction layer; built to static files served by FastAPI).
- **Product models:** Called **only** through the model adapter (`C5`) with explicit API keys from `C3`. (Separate from Kiro coding models.)

## Verification Commands
- Fast check (lint, types, headers, secrets): `python scripts/verify.py --fast`
- Full check (fast + unit, property, adversarial tests): `python scripts/verify.py`
- Component check: `python scripts/verify.py --component cNN`

## Banned Patterns (Use the Supported Wrapper Instead)
- Reading environment variables outside `C3` (use `C3` config accessors).
- Bare `except:` or swallowed errors (raise `AppError` with component and step).
- Default file paths or silent fallbacks (fail loudly with `AppError`).
- Calling product model SDKs directly outside `C5`.

## Enforced by Tooling
- `ruff` (banned patterns, bare `except`, env reads outside `C3`), `mypy`/`pyright` (strict types), `eslint` + `tsc` (frontend).
- `detect-secrets`/`gitleaks` (pre-commit secret scan).
- `import-linter` (blocks cross-component imports).
- `scripts/check_headers.py` (required file headers) and `scripts/check_assets.py` (scene manifest & size budget).