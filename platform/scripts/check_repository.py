"""Check the Git index without printing possible secret values or business content."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
ROOT_FILES = {".gitignore", ".gitattributes", "AGENTS.md", "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "平台建设方案.md", "启动平台.bat"}
SOURCE_DIRS = {"static", "scripts", "tests", "平台文档", "config", "migrations"}
FORBIDDEN_PARTS = {"data", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"}
FORBIDDEN_SUFFIXES = {".zip", ".sqlite", ".sqlite3", ".db", ".log", ".pyc", ".pyo", ".pem", ".key"}
SECRET_PATTERNS = [
    ("GitHub credential", re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("AWS access identifier", re.compile(rb"AKIA[0-9A-Z]{16}")),
    ("private key", re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("API credential", re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_-]{35,}")),
]


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    if result.returncode:
        raise SystemExit("Git index could not be read; run this check inside the project repository.")
    return result.stdout


def allowed(name: str) -> bool:
    p = PurePosixPath(name)
    if any(part in FORBIDDEN_PARTS or part.startswith(".env") for part in p.parts):
        return False
    if p.suffix.lower() in FORBIDDEN_SUFFIXES or re.search(r"\.(?:sqlite3?|db)-", p.name, re.I):
        return False
    if name in ROOT_FILES:
        return True
    if name.startswith(".github/"):
        return name == ".github/CODEOWNERS" or p.suffix in {".yml", ".yaml", ".md"}
    if len(p.parts) < 2 or p.parts[0] != "platform":
        return False
    if len(p.parts) == 2:
        return p.suffix in {".py", ".md"} or p.name.startswith("requirements") and p.suffix == ".txt"
    if p.parts[1] not in SOURCE_DIRS:
        return False
    if name.startswith("platform/平台文档/前期调研/") and p.suffix == ".json":
        return False
    # Source assets may contain icons; screenshots/documents belong in data, not docs/tests.
    if p.parts[1] != "static" and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".glb", ".blend"}:
        return False
    return True


def main() -> None:
    names = [n.decode("utf-8") for n in git("ls-files", "-z").split(b"\0") if n]
    if not names:
        raise SystemExit("No indexed source files found. Stage the intended source before checking.")
    problems = []
    for name in names:
        if not allowed(name):
            problems.append(f"Excluded path indexed: {name}")
            continue
        if name.startswith("platform/static/vendor/"):
            continue
        content = git("show", ":" + name)
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(content):
                problems.append(f"Possible {label} in indexed source: {name}")
    if problems:
        raise SystemExit("\n".join(problems))
    print(f"PASS: {len(names)} tracked source files; business/runtime paths excluded; no matched credential patterns.")


if __name__ == "__main__":
    main()
