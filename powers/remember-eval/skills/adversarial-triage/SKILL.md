---
name: adversarial-triage
description: Triage failures found by Crew's adversarial check-in workflow. Use when reviewing adversarial reports.
---
# Adversarial Triage

1. Reproduce the failure locally with the exact check-in input and note pool.
2. Classify the root cause: eligibility (`C2`), filter (`C9`), fit prompt (`C10`), or trust layer (`C6`).
3. Fix the root cause, promote good failures by hand into `evals/scenarios.json` (`dev` split only) or `backend/tests/adversarial/`, and update `docs/failure_map.md`.