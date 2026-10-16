"""Security audit script: Scan for exposed secrets, API keys, and sensitive tokens."""

import os
import re

PATTERNS = [
    re.compile(r"""(?:api[_-]?key|secret|password|bearer|auth[_-]?token|private[_-]?key)\s*[:=]\s*["'][A-Za-z0-9_\-\.]{8,}["']""", re.IGNORECASE),
    re.compile(r"""-----BEGIN (?:RSA|OPENSSH|EC|DSA|PRIVATE)? KEY-----"""),
    re.compile(r"""ghp_[A-Za-z0-9]{36}"""),
    re.compile(r"""glpat-[A-Za-z0-9\-_]{20,}"""),
]

EXCLUDE_DIRS = {".git", "__pycache__", "build", "dist", ".pytest_cache", "venv", ".venv"}
EXCLUDE_FILES = {"security_audit.py"}

def scan():
    findings = []
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for f in files:
            if f in EXCLUDE_FILES:
                continue
            if not f.endswith((".py", ".json", ".yml", ".yaml", ".toml", ".ps1", ".sh", ".md", ".txt", ".env")):
                continue
            path = os.path.join(root, f)
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as fp:
                    for idx, line in enumerate(fp, 1):
                        for p in PATTERNS:
                            if p.search(line):
                                findings.append((path, idx, line.strip()[:80]))
            except Exception:
                pass
    return findings

if __name__ == "__main__":
    import sys
    results = scan()
    if results:
        print(f"Found {len(results)} potential secrets:")
        for path, line_no, content in results:
            print(f"  {path}:{line_no}: {content}")
        sys.exit(1)
    else:
        print("PASS: Zero hardcoded secrets, private keys, or tokens detected.")
        sys.exit(0)
