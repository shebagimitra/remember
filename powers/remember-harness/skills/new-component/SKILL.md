---
name: new-component
description: Scaffold and structure a new backend component following C2 (Eligibility). Use when starting any component C2-C14.
---
# New Component

1. Run `python powers/remember-harness/scripts/scaffold_component.py --id <cNN> --module <path> --purpose "<one-line>"`.
2. Import ONLY from `backend.app.contracts` and `backend.app.config` (C3)—never another component.
3. Follow the exact structure, naming, and error style of golden component C2 (`backend/app/harness/eligibility.py`).
4. Pass `now: datetime` as a parameter; never call `datetime.now()`.