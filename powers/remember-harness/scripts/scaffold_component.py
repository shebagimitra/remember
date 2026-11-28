#!/usr/bin/env python3
"""
Purpose: Scaffold a new Remember backend component with required header, IN/OUT/FAILS-WITH docstring, and test stub.
Input: CLI args --id (e.g. c02), --module (e.g. backend/app/harness/eligibility.py), --purpose.
Output: New Python module and matching unit test stub (refuses to overwrite existing files).
Called by: Developer or agent running the new-component skill.
Calls: Python stdlib only (argparse, pathlib).
If it breaks check: Verify target directory exists and file does not already exist.
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

MODULE_TEMPLATE = '''"""
Purpose: {purpose}
Input: TODO (C1 contract types)
Output: TODO (C1 contract types)
Called by: TODO
Calls: backend.app.contracts, backend.app.config
If it breaks check: Run `python scripts/verify.py --component {cid}` and see docs/failure_map.md ({cid_upper}).
"""
from __future__ import annotations


def run() -> None:
    """
    IN: TODO
    OUT: TODO
    FAILS-WITH: AppError
    """
    raise NotImplementedError
'''

TEST_TEMPLATE = '''"""Unit tests for {cid_upper} ({module})."""
from __future__ import annotations


def test_{cid}_placeholder() -> None:
    assert True
'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a Remember backend component")
    parser.add_argument("--id", required=True, help="Component ID, e.g. c02")
    parser.add_argument("--module", required=True, help="Relative module path under backend/app/")
    parser.add_argument("--purpose", required=True, help="One-line purpose")
    args = parser.parse_args()

    mod_path = ROOT / args.module
    test_path = ROOT / "backend/tests/unit" / f"test_{args.id}.py"

    if mod_path.exists():
        print(f"REFUSED: {args.module} already exists.")
        return 1
    mod_path.parent.mkdir(parents=True, exist_ok=True)
    mod_path.write_text(
        MODULE_TEMPLATE.format(purpose=args.purpose, cid=args.id, cid_upper=args.id.upper()),
        encoding="utf-8",
    )
    print(f"Created {args.module}")

    if not test_path.exists():
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(
            TEST_TEMPLATE.format(cid=args.id, cid_upper=args.id.upper(), module=args.module),
            encoding="utf-8",
        )
        print(f"Created {test_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())