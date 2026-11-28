---
inclusion: manual
---
# Handoff State (Remember)

> Rule: Append new milestone sections at the bottom with an incrementing number. **Higher-numbered sections win** on any conflict.

## Milestone 0: Setup & Planning (Current — Newest)

### 1. How to work with me
- **Project:** Remember (Kiroween 2026 — Costume Contest + Best Demo).
- **Surfaces:** Kiro IDE (main build, one new tab per step, PBT); Kiro CLI (Crew engine only); Kiro Crew (adversarial checks, scheduled evals, browser smoke tests). Web and MCP not used.
- **Verify commands:** `python scripts/verify.py --fast` (lint/types/headers/secrets) and `python scripts/verify.py` (full).
- **Preferences:** Enforce rules in code over prose; keep prose short; never invent Kiro/API facts (mark `VERIFY`).

### 2. Component status table
| ID | Component | Status |
|---|---|---|
| C0 | Guardrails & `verify.py` | NOT STARTED |
| C1 | Contracts & Fixtures | NOT STARTED |
| C2 | Eligibility (Golden) | NOT STARTED |
| C3–C19 | Remaining components | NOT STARTED |

### 3. Data facts and decisions
- `Decision` includes `near` and `tone_ok`.
- `written_at` is omitted/hidden from reveals.
- Cross-sender `none` uses a count-safe message; valid `none` resolves to the scene loader's `none` screen; errors always show `"The demo is resting right now. Please try again in a moment."`
- `S12` and `S13` are stored in `seed/seed.json`.
- Builder already has scene code from `scenes_spec.md` (to be supplied at Stage 6 / Stage 8).

### 4. Latest measured results
- None yet (`NOT MEASURED`).

### 5. Open issues and queued fixes
- Pending builder inputs: J5 voice note file (`assets/audio/`), Gemini API key in local `.env`, hosting provider choice, ElevenLabs license check.

### 6. Rules that must not be broken
- Verbatim human words only; zero count/existence leaks; no AI impersonation; model proposes / code verifies; loud typed errors (no silent fallbacks); private context stays private; never gitignore `.kiro/`.

### 7. What is unconfirmed (`VERIFY`)
- Exact model IDs and multipliers in local Kiro IDE selector.
- Whether Kiro IDE honors `chat.disableInheritingDefaultResources` (verified for CLI).
- Where Kiro IDE places generated PBT tests.
- Gemma 4 via Gemini API: structured-output support, E2B/E4B availability, free-tier limits/terms.

### 8. Next actions in order
1. Finish Stage 2 Batch 3 (`harness.md`, `frontend.md`, `tests.md`).
2. Complete Stages 3–8 (guardrails, agents, hooks, powers, evals/seed, spec prompts).
3. Install into repo and prove guardrails on empty skeleton (Section 9 of setup guide).
4. Build C1 (Contracts) and C2 (Golden Component — Eligibility).