---
name: held-out-rules
description: Rules protecting the held-out evaluation split from contamination. Use when auditing or running held-out evals.
---
# Held-Out Rules

1. Builder agents are strictly denied read/shell access to `evals/heldout/**`.
2. Held-out scenarios are paraphrased variants of key rows (film live moments 15-17 and breakup ladder 11-14)—never copies of dev text.
3. Run `--eval-heldout` only manually or via Crew; never promote Crew-generated adversarial cases into `evals/heldout/`.