#!/usr/bin/env python3
"""Generic zero-leak privacy, secret, and Python 3.9 AST gate for AppResearchKit."""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_PATTERNS = [
    # Absolute local user home paths
    r"/Users/[A-Za-z0-9_.-]+",
    r"/home/[A-Za-z0-9_.-]+",
    r"[A-Za-z]:\\\\Users\\\\[A-Za-z0-9_.-]+",
    # Apple physical device UDID
    r"00008[0-9A-Fa-f]{3}-[0-9A-Fa-f]{4,}",
    # Personal email domains
    r"[A-Za-z0-9._%+-]+@(?:gmail|qq|icloud|163|hotmail|outlook)\.com",
    # Common secret/key formats
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
    r"AIza[0-9A-Za-z\-_]{35}",
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{20,}\b",
    r"\bsk-[0-9A-Za-z]{20,}\b",
    r"\bLTAI[0-9A-Za-z]{12,}\b",
    r"\bEAA[0-9A-Za-z]{20,}\b",
    r"\bAKIA[0-9A-Z]{16}\b",
]
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules", "dist"}
SCAN_EXTS = (".py", ".js", ".html", ".css", ".md", ".sh", ".swift", ".yml", ".yaml", ".txt", ".json")
SELF_FILE = os.path.abspath(__file__)


def build_forbidden_regex() -> "re.Pattern[str]":
    """Build combined regex from generic rules plus optional PRIVACY_EXTRA_TERMS env var."""
    patterns = list(BASE_PATTERNS)
    extra_raw = os.environ.get("PRIVACY_EXTRA_TERMS", "")
    for term in extra_raw.split(","):
        cleaned = term.strip()
        if cleaned:
            patterns.append(re.escape(cleaned))
    return re.compile("|".join(patterns), re.IGNORECASE)


def main() -> int:
    forbidden_re = build_forbidden_regex()
    errors = []
    for forbidden_dir in ("data/apps", "bin/media_helper"):
        if os.path.exists(os.path.join(ROOT, forbidden_dir)):
            errors.append(f"Forbidden local artifact present: {forbidden_dir}")

    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            if os.path.abspath(fp) == SELF_FILE:
                continue
            rel = os.path.relpath(fp, ROOT)
            if fn.endswith(".py"):
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        src = f.read()
                    ast.parse(src, filename=rel, feature_version=(3, 9))
                except SyntaxError as exc:
                    errors.append(f"Python 3.9 AST error in {rel}: {exc}")
            if fn.endswith(SCAN_EXTS):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    for idx, line in enumerate(f, 1):
                        m = forbidden_re.search(line)
                        if m:
                            errors.append(f"Privacy leak match in {rel}:{idx} -> {m.group(0)!r}")

    if errors:
        print("PRIVACY / AST GATE FAILED:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        return 1
    print("PRIVACY & PYTHON 3.9 AST GATE PASSED (0 leaks, 0 syntax errors).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
