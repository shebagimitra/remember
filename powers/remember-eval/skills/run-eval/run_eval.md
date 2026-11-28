---
name: run-eval
description: Run the dev evaluation suite across baselines and the harness. Use when measuring matcher quality.
---
# Run Eval

1. Run `python powers/remember-eval/scripts/run_eval_wrapper.py --split dev --repeats 3` (or `python scripts/verify.py --eval-dev`).
2. Compare all approaches (similarity baseline, direct small model, full harness) on the **exact same note pool and facts**.
3. Save the timestamped `EvalSummaryReport` JSON/Markdown under `evals/results/`.