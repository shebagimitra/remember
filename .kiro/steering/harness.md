---
inclusion: fileMatch
fileMatchPattern: "backend/app/harness/**"
---
# Harness Rules

## Judgment & Design Rules
- **Pure functions first:** Eligibility (`C2`), filtering (`C9`), and trust verification (`C6`) must be pure, deterministic functions with zero I/O or model calls.
- **Injected time:** Pass `now: datetime` explicitly as a parameter; never read the system clock.
- **Controlled vocabularies:** Filter and route exclusively on `backend/app/contracts/vocab.py` enums—never on free-text summaries or reasons.
- **Prompt design:** Every model prompt in `backend/app/prompts/` must show the exact target JSON schema and a concrete example (drawn from outside the eval set).
- **Parse once at the boundary:** Treat all model output as untrusted external data; parse and validate it once into a Pydantic contract (`C1`) inside `C5`, then trust the typed model downstream.
- **No silent fallbacks:** Unclassifiable intent may map to `pumpkin` only as valid model output; malformed JSON, unknown enums, or timeouts must raise `AppError`.

## Enforced by Tooling
- Strict Pydantic validation (`extra="forbid"`) and controlled enum types (`C1`, `C5` tests).
- No cross-component imports (`import-linter`); only `contracts/` and `C3` allowed.
- No bare `except` or env reads outside `C3` (`ruff`).
- Eligibility, shortlist membership, verbatim text, and zero-count invariants (Hypothesis PBT in `C2`, `C6`, `C9`).