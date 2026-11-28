#!/usr/bin/env python3
"""
Purpose: Verify every Python module under backend/app/ and scripts/ has the required framework header.
Input: Python files in backend/app/ and scripts/.
Output: Exit code 0 if all headers are valid, 1 with offending files otherwise.
Called by: scripts/verify.py, git pre-commit hook.
Calls: Python stdlib only (ast, pathlib).
If it breaks check: Add the 6 required header fields to the module docstring of the listed file.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_DIRS = [ROOT / "backend/app", ROOT / "scripts"]
REQUIRED_FIELDS = [
    "Purpose:",
    "Input:",
    "Output:",
    "Called by:",
    "Calls:",
    "If it breaks check:",
]


def check_file(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        return [f"SyntaxError: {exc}"]
    doc = ast.get_docstring(tree) or ""
    missing = [field for field in REQUIRED_FIELDS if field not in doc]
    return missing


def main() -> int:
    failures: list[str] = []
    for base in TARGET_DIRS:
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if path.name == "__init__.py":
                continue
            missing = check_file(path)
            if missing:
                rel = path.relative_to(ROOT)
                failures.append(f"  {rel}: missing {', '.join(missing)}")
    if failures:
        print("FAIL: Missing required module header fields:\n" + "\n".join(failures))
        return 1
    print("PASS: All module headers valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())