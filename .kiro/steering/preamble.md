---
inclusion: always
---
# Shared Builder Preamble

You are building ONE component of a modular system.
SCOPE: Create or edit only the files listed in the current spec. Do not modify other files or provided tests. Use only listed dependencies. If a fact about an external service or requirement is missing, STOP and ask. Follow the structure of the golden component C2.
QUALITY: Fix root causes; no workarounds or comments justifying shortcuts.
DONE MEANS: `python scripts/verify.py` passes and you paste its verbatim output.
REPORTING (max 15 lines): files created/edited, assumptions, anything not done, and any `VERIFY` items.

## Enforced by Tooling (Not Prose)
- Secrets blocked (`detect-secrets`/`gitleaks`); `.env` and `evals/heldout/**` read-denied in agent permissions.
- No bare `except`, swallowed errors, default paths, or env reads outside `C3` (`ruff`).
- Strict types (`mypy`/`pyright`, `tsc`), file headers (`check_headers.py`), and component import isolation (`import-linter`).