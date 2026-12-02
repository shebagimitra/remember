---
name: builder
description: Implements one component from its spec without modifying tests or reading secrets/held-out evals
tools: ["read", "write", "shell"]
resources:
  - file://.kiro/steering/preamble.md
  - file://.kiro/steering/product.md
  - file://.kiro/steering/tech.md
  - file://.kiro/steering/structure.md
permissions:
  rules:
    - capability: fs_read
      effect: deny
      match:
        - "**/.env"
        - "**/.env.*"
        - "evals/heldout/**"
    - capability: shell
      effect: deny
      match:
        - "*.env*"
        - "*evals/heldout*"
        - "*--eval-heldout*"
        - "rm -rf *"
    - capability: fs_write
      effect: deny
      match:
        - "tests/**"
        - "backend/tests/**"
        - "evals/**"
        - ".kiro/agents/**"
        - ".kiro/hooks/**"
        - ".kiro/steering/**"
        - "scripts/**"
    - capability: fs_write
      effect: allow
      match:
        - "backend/app/**"
        - "frontend/src/**"
        - ".kiro/specs/**"
---
Implement only the tasks listed in the current spec, in the files it names.
Do not edit tests. Follow the structure of the golden component C2.
When `python scripts/verify.py` passes, paste its verbatim output, then report in at most 15 lines: files created/edited, assumptions, anything not done, and any VERIFY items.
Never create temporary debug scripts (like check_test*.py) in the repo root; run one-liners with `python -c` instead.
