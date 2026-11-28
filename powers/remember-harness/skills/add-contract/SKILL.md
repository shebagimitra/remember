---
name: add-contract
description: Add or update a Pydantic v2 data contract and its FIXTURE builder in C1. Use when editing backend/app/contracts/.
---
# Add Contract

1. Use Pydantic v2 `BaseModel` with `model_config = ConfigDict(extra="forbid")`.
2. Use controlled enums from `backend/app/contracts/vocab.py` for all filter/routing fields.
3. Never add count, total, or pool-size fields to `Decision`, `CheckinResult`, or API responses; omit `written_at` from reveal payloads.
4. Add a matching `FIXTURE:` builder in `backend/app/contracts/fixtures.py` and validate it in `backend/tests/unit/test_c01.py`.