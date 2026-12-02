#!/usr/bin/env python3
"""
Purpose: Single verification runner for Remember (replaces Makefile).
Input: CLI flags (--fast, --component cNN, --eval-dev, --eval-heldout, --doctor).
Output: Exit code 0 on pass, non-zero on failure, with clear step diagnostics.
Called by: Developer, Kiro hooks (H1-H4), builder/verifier agents, CI.
Calls: ruff, mypy, lint-imports, pytest, npm/vitest, check_headers.py, check_assets.py.
If it breaks check: Run failing subcommand directly; inspect docs/failure_map.md (C0).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    ("Google/Gemini API key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("Anthropic API key", re.compile(r"sk-ant-[0-9A-Za-z\-_]{20,}")),
    ("Generic hardcoded key", re.compile(r"""(?i)(api_key|secret_key)\s*=\s*["'][A-Za-z0-9\-_]{16,}["']""")),
]
SCAN_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml", ".md", ".toml"}
IGNORE_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".mypy_cache", ".ruff_cache"}


def run_cmd(label: str, cmd: list[str], cwd: Path = ROOT) -> bool:
    print(f"\n==> [{label}] {' '.join(cmd)}")
    executable = shutil.which(cmd[0])
    if executable is None:
        print(f"FAIL: [{label}] executable not found: {cmd[0]}")
        return False
    proc = subprocess.run([executable, *cmd[1:]], cwd=str(cwd))
    if proc.returncode != 0:
        print(f"FAIL: [{label}] exited with {proc.returncode}")
        return False
    print(f"PASS: [{label}]")
    return True


def scan_secrets() -> bool:
    print("\n==> [secrets] scanning repo for hardcoded secrets")
    findings: list[str] = []
    for path in ROOT.rglob("*"):
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.name == ".env" or path.suffix not in SCAN_EXTS:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                findings.append(f"  {path.relative_to(ROOT)}: possible {label}")
    if findings:
        print("FAIL: [secrets] potential secrets found:\n" + "\n".join(findings))
        return False
    print("PASS: [secrets]")
    return True


def check_kiro_not_gitignored() -> bool:
    gitignore = ROOT / ".gitignore"
    if gitignore.exists():
        for line in gitignore.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped in {".kiro", ".kiro/", "/.kiro", "/.kiro/"}:
                print("FAIL: [doctor] .kiro/ is listed in .gitignore (forbidden by Kiroween rules)")
                return False
    return True


def run_doctor() -> int:
    print("==> [doctor] checking environment and repo health")
    ok = check_kiro_not_gitignored()
    env_file = ROOT / ".env"
    env_vars: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()
    required = ["MODEL_PROVIDER", "MODEL_NAME", "MODEL_API_KEY"]
    for key in required:
        present = bool(os.environ.get(key) or env_vars.get(key))
        status = "SET" if present else "MISSING"
        print(f"  env {key}: {status}")
        if not present:
            ok = False
    print(f"  seed/seed.json: {'FOUND' if (ROOT / 'seed/seed.json').exists() else 'MISSING'}")
    print(f"  assets/scenes/scenes.json: {'FOUND' if (ROOT / 'assets/scenes/scenes.json').exists() else 'MISSING'}")
    return 0 if ok else 1


def run_fast() -> bool:
    ok = True
    ok &= scan_secrets()
    ok &= run_cmd("headers", [sys.executable, "scripts/check_headers.py"])
    if (ROOT / "assets/scenes/scenes.json").exists():
        ok &= run_cmd("assets", [sys.executable, "scripts/check_assets.py"])
    if shutil.which("ruff"):
        ok &= run_cmd("ruff", ["ruff", "check", "."])
    else:
        print("WARN: [ruff] not installed yet; install dev dependencies before building C1+")
    if shutil.which("mypy") and (ROOT / "backend/app").exists():
        ok &= run_cmd("mypy", ["mypy", "backend/app"])
    if shutil.which("lint-imports") and (ROOT / "backend/app").exists():
        ok &= run_cmd("import-linter", ["lint-imports"])
    if (ROOT / "frontend/package.json").exists() and shutil.which("npm"):
        ok &= run_cmd("frontend-typecheck", ["npm", "run", "typecheck"], cwd=ROOT / "frontend")
        ok &= run_cmd("frontend-lint", ["npm", "run", "lint"], cwd=ROOT / "frontend")
    return ok


def run_tests(component: str | None = None) -> bool:
    ok = True
    tests_dir = ROOT / "backend/tests"
    if tests_dir.exists() and any(tests_dir.rglob("test_*.py")):
        cmd = [sys.executable, "-m", "pytest", "backend/tests"]
        if component:
            cmd.extend(["-k", component])
        ok &= run_cmd("pytest", cmd)
    else:
        print("INFO: [pytest] no backend tests yet (empty skeleton)")
    if not component and (ROOT / "frontend/package.json").exists() and shutil.which("npm"):
        ok &= run_cmd("vitest", ["npm", "run", "test", "--", "--run"], cwd=ROOT / "frontend")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Remember verification runner")
    parser.add_argument("--fast", action="store_true", help="Run lint, types, headers, secrets only")
    parser.add_argument("--component", type=str, help="Run tests for one component (e.g. c02)")
    parser.add_argument("--eval-dev", action="store_true", help="Run dev eval suite")
    parser.add_argument("--eval-heldout", action="store_true", help="Run held-out eval suite (human/Crew only)")
    parser.add_argument("--doctor", action="store_true", help="Check repo and env health without printing secrets")
    args = parser.parse_args()

    if args.doctor:
        return run_doctor()
    if args.eval_dev:
        return 0 if run_cmd("eval-dev", [sys.executable, "evals/run_eval.py", "--split", "dev"]) else 1
    if args.eval_heldout:
        return 0 if run_cmd("eval-heldout", [sys.executable, "evals/run_eval.py", "--eval-heldout"]) else 1
    if args.component:
        return 0 if run_tests(component=args.component) else 1

    ok = run_fast()
    if not args.fast:
        ok &= run_tests()
    print("\n=== VERIFY:", "PASS ===" if ok else "FAIL ===")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
