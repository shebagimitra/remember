---
name: add-permanent-check
description: Convert a fixed bug into a permanent automated check and update the failure map. Use after resolving any failure or regression.
---
# Add Permanent Check

1. Choose the highest enforcement level that works: (a) architecture/types, (b) lint/import rule, (c) adversarial or property test in `backend/tests/adversarial/`.
2. Prove the new check fails on the original bug and passes with the fix.
3. Update the failure map using:
   `python powers/modular-build/scripts/append_failure.py --symptom "<symptom>" --component "<cNN>" --check "<command>"`