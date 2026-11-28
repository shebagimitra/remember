---
name: scoped-fix
description: Reproduce a bug, make the smallest justified edit in listed files only, and verify. Use when fixing a failing test or regression.
---
# Scoped Fix

1. Reproduce the failure first with the exact failing command; paste the failing output.
2. Edit ONLY the files listed in the fix request. Do not touch unrelated files or provided tests.
3. Make the smallest change the evidence justifies.
4. Run `python scripts/verify.py` and paste the verbatim passing output.
5. If a fix fails twice, STOP, name the shared assumption both attempts made, and escalate.