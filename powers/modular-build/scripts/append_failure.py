#!/usr/bin/env python3
"""
Purpose: Append a new failure-localization row to both docs/failure_map.md and .kiro/steering/failure_map.md.
Input: CLI args --symptom, --component, --check.
Output: Appended Markdown table row in both failure maps.
Called by: Developer or agent running the add-permanent-check skill.
Calls: Python stdlib only (argparse, pathlib).
If it breaks check: Confirm both failure_map.md files exist and end with a Markdown table.
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGETS = [ROOT / "docs/failure_map.md", ROOT / ".kiro/steering/failure_map.md"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Append a row to the failure localization maps")
    parser.add_argument("--symptom", required=True)
    parser.add_argument("--component", required=True)
    parser.add_argument("--check", required=True)
    args = parser.parse_args()

    row = f"| {args.symptom} | {args.component} | {args.check} |\n"
    for target in TARGETS:
        if target.exists():
            with target.open("a", encoding="utf-8") as fh:
                fh.write(row)
            print(f"Updated {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())