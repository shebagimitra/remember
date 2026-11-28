#!/usr/bin/env python3
"""
Purpose: Safe CLI wrapper invoking evals/run_eval.py with explicit split selection.
Input: --split (dev | heldout) and optional --repeats (default 3).
Output: Delegates to evals/run_eval.py and returns its exit code.
Called by: Developer, Crew, or agents running the run-eval skill.
Calls: evals/run_eval.py.
If it breaks check: Confirm evals/run_eval.py (C18) exists and MODEL_API_KEY is set via verify.py --doctor.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Remember evaluation suite")
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()

    script = ROOT / "evals/run_eval.py"
    if not script.exists():
        print("FAIL: evals/run_eval.py not built yet (component C18).")
        return 1
    cmd = [sys.executable, str(script), "--split", args.split, "--repeats", str(args.repeats)]
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


if __name__ == "__main__":
    raise SystemExit(main())