---
inclusion: always
---
# Product: Remember

Remember is a private app where people leave notes, photos, and voice recordings for loved ones in advance, revealed when a recipient's check-in fits. The AI helps senders recall specific memories and helps recipients receive the right words at the right time—it never replaces the human voice.

## Hard Rules (Judgment & Product Invariants)
1. **Verbatim human words only:** Revealed text/media always comes from the database by ID, never generated, edited, or paraphrased by the model.
2. **Zero count or existence leakage:** Never reveal or imply how many notes exist or whether any exist (in UI, chips, scenes, none-messages, errors, or timing).
3. **No AI impersonation:** The AI never writes or speaks as a sender; interview prompts ask questions only.
4. **Model proposes, code verifies:** Every model output is parsed once into a Pydantic contract; any chosen `contribution_id` must exist in the deterministic shortlist.
5. **Fail loudly, never silently:** Invalid model output, timeouts, or provider errors become typed errors shown as `"The demo is resting right now. Please try again in a moment."`—never a default scene or a fake `none` decision.
6. **Private context stays private:** `reveal_safe=False` notes, index cards, and recipient check-ins are never shown or echoed to the other person.

## Demo Decisions
- No user authentication; each visitor gets an isolated SQLite sandbox cloned from `seed.db`.
- Current time (`now`) is always passed as a parameter from the demo clock, never read from the system clock.
- `written_at` is omitted/hidden from reveals.
- Valid `none` decisions resolve to the scene loader's `none` screen with a count-safe message; errors never route there.

## Enforced by Tooling (Do Not Rely on Prose Alone)
- No count/pool-size fields in contracts or API responses (`C1`, `C12` tests).
- `written_at` omitted from `RevealPayload` (`C1`, `C6`, `C17` tests).
- Shortlist membership, verbatim text, and pool-agnostic `none` responses (Hypothesis PBT in `C2`, `C6`).