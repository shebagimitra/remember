---
name: model-call
description: Make a product-model call through C5 with structured output and loud typed errors. Use when working on C5, C7, C8, or C10.
---
# Product Model Call

1. Call product models ONLY through `C5` (`backend/app/models/adapter.py`); never import provider SDKs elsewhere.
2. Read `MODEL_API_KEY` ONLY via `C3` (`backend/app/config.py`) and pass it explicitly to the client.
3. Store prompts in `backend/app/prompts/*.txt`; every prompt must show the exact target JSON schema and a non-eval example.
4. On invalid JSON, schema mismatch, timeout, or rate limit (after 1 retry), raise `AppError`—never silently fall back to a default scene or `Decision(none)`.