#!/usr/bin/env python3
"""Run pre-test validation, then targeted unittest modules or test names."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def main(argv: list[str]) -> int:
    validation = subprocess.run([sys.executable, "-B", str(ROOT / "validate_code.py")], cwd=ROOT)
    if validation.returncode != 0:
        print("Pre-test validation failed; targeted tests were not run.", file=sys.stderr)
        return validation.returncode
    if not argv:
        print("Usage: python -B run_tests.py <test_module[.Class[.test]]> [...]", file=sys.stderr)
        return 2
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q", *argv], cwd=ROOT)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
