---
name: hard-rules
description: Checklist of Remember's non-negotiable product invariants. Use when building or verifying C2, C6, C11, or C12.
---
# Remember Hard Rules

- **Verbatim words only:** `RevealPayload.text` comes from DB by ID, never from model output.
- **Zero count leaks:** Pool size 0 and pool size N must produce identical `NonePayload`, chips, and ≥ 2 s scene timing.
- **Shortlist check:** Chosen `contribution_id` must be in `CandidateShortlist.allowed_ids` (`C6`).
- **Private context:** `reveal_safe=False` notes, index cards, and recipient check-ins are never shown or echoed.
- **Nudges:** Topic-level only (`IntentCard.topic_label`); suppressed when `preference == "space"`.