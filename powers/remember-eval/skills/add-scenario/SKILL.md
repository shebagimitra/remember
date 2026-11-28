---
name: add-scenario
description: Add a new scenario to evals/scenarios.json following the EvalScenario contract. Use when adding regression or eval cases.
---
# Add Eval Scenario

1. Add entries only to `evals/scenarios.json` with `"split": "dev"`—never write to `evals/heldout/`.
2. Required fields: `id`, `split`, `check_in`, `recipient_id`, `person_filter_id`, `event_id`, `acceptable` (list of note IDs or `"none"`), `must_not_show` (list of note IDs, `"any_other_sender"`, or `"all"`).
3. Validate `evals/scenarios.json` against `EvalScenario` (`C1`) via `python scripts/verify.py --component c18`.