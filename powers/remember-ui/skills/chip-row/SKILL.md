---
name: chip-row
description: Build the fixed one-tap request chip row in RecipientPane. Use when creating or editing request chips.
---
# Request Chip Row

1. Render the **fixed, always-visible 7-chip menu** from `GET /api/state` (`chips`)—never hide, disable, or generate chips based on which notes exist.
2. Combine with the optional person filter (`person_filter_id`) when submitting `POST /api/checkins` with `chip_id`.
3. Use UI SDK interaction behaviors for focus/keyboard selection (`VERIFY` exact React component import names from your installed UI SDK package).