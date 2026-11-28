---
name: reveal-card
description: Build the RevealCard and audio player (C17). Use when rendering revealed notes, photos, or J5 voice notes.
---
# Reveal Card (C17)

1. Render `RevealPayload.sender_name` and `RevealPayload.text` **verbatim**—never truncate, summarize, or rewrite.
2. **Omit `written_at` completely** (locked decision: keep written dates hidden/absent from the reveal UI).
3. If `tier == "near"`, display `RevealPayload.framing` above the note.
4. For `type == "voice"` (e.g. J5), render an accessible pixel-styled audio player loading `media_url` (`GET /media/...`) with an optional transcript toggle (off by default).