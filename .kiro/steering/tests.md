---
inclusion: fileMatch
fileMatchPattern:
  - "tests/**"
  - "backend/tests/**"
  - "frontend/src/**/*.test.*"
---
# Testing Rules

## Layout & Conventions
- **Backend layout:** `backend/tests/unit/`, `backend/tests/property/`, `backend/tests/adversarial/`, `backend/tests/integration/`.
- **Frontend layout:** `vitest` tests alongside components (`frontend/src/**/*.test.ts(x)`).
- **Fixtures:** All synthetic fixture text fields must start with `FIXTURE:` so they can never be mistaken for real or seed data.
- **Adversarial tests:** Every component includes permanent adversarial tests in `backend/tests/adversarial/` targeting the rules that would hurt most if broken; they run on every `python scripts/verify.py`.
- **Read-only boundary:** Builder agents must never edit provided tests; tests are written from requirements/contracts before implementation.
- **Behavior over internals:** Test observable contracts and invariants; delete or fix any test that still passes when the behavior breaks.

## Enforced by Tooling
- Builder agent `fs_write` permission denies `tests/**` and `backend/tests/**`; `fs_read` and `shell` deny `evals/heldout/**`.
- `python scripts/verify.py` runs unit, property (Hypothesis), adversarial, and frontend (`vitest`) suites.
- `mutmut` mutation testing on `C2` and `C6`.