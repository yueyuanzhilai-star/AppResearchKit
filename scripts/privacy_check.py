#!/usr/bin/env python3
"""Zero-leak privacy & AST gate for AppResearchKit open-source repository."""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN_PATTERNS = [
    r"/Users/[A-Za-z0-9_.-]+",
    r"\bjensen\b",
    r"\bantigravity\b",
    r"lightinlife",
    r"FlipYear",
    r"CarDock",
    r"DashDock",
    r"\bfinelo\b",
    r"cleansnap",
    r"yueyuanzhilai",
    r"00008[0-9A-Fa-f]{3}-[0-9A-Fa-f]{4,}",
    r"[A-Za-z0-9._%+-]+@(?:gmail|qq|icloud|163)\.com",
]
FORBIDDEN_RE = re.compile("|".join(FORBIDDEN_PATTERNS), re.IGNORECASE)
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules", "dist"}
SELF_FILE = os.path.abspath(__file__)

def main() -> int:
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
            if fn.endswith((".py", ".js", ".html", ".css", ".md", ".sh", ".swift", ".yml", ".yaml", ".txt")):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    for idx, line in enumerate(f, 1):
                        m = FORBIDDEN_RE.search(line)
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
