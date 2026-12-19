"""Check the Git index without printing possible secret values or business content."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
ROOT_FILES = {".gitignore", ".gitattributes", "AGENTS.md", "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "平台建设方案.md", "启动平台.bat"}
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
    if name.startswith("yanji-07/"):
        return name[9:] in {
            "BUILD.md",
            "app/blend_worker.py",
            "app/checks.py",
            "app/compare22.css",
            "app/compare22.js",
            "app/discover22.css",
            "app/discover22.js",
            "app/docling06.py",
            "app/evidence04.css",
            "app/evidence04.js",
            "app/evidence04.py",
            "app/express22.css",
            "app/express22.js",
            "app/handoff.css",
            "app/handoff.js",
            "app/home22.css",
            "app/home22.js",
            "app/index.html",
            "app/migrate.py",
            "app/yanji.ico",
            "app/intro06.mp4",
            "app/local.py",
            "app/office_canvas.py",
            "app/package-lock.json",
            "app/package.json",
            "app/persist.js",
            "app/requirements.txt",
            "app/service.py",
            "app/sessions.py",
            "app/verify06.css",
            "app/verify06.js",
            "app/verify06.py",
            "build.ps1",
            "desktop/Entry.cs",
        }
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
        if name == "yanji-07/app/intro06.mp4":
            import hashlib
            if hashlib.sha256(content).hexdigest() != "fe9472d1f72568e9c9f87406ec8abc0499d7e338f327325da28da29837089551":
                problems.append("Review authorization for changed tutorial media")
        if name == "yanji-07/app/index.html":
            # Scan actual JPEG and GLB bytes as well as the surrounding application code.
            import base64
            def decoded(match):
                raw = base64.b64decode(match[2], validate=True)
                expected = b"glTF" if b"glb" in match[1] else bytes.fromhex("ffd8ff")
                return raw if raw.startswith(expected) else match[0]
            content = re.sub(rb'(data:image/jpeg;base64,|"glb": ")([A-Za-z0-9+/]{256,}={0,2})', decoded, content)
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(content):
                problems.append(f"Possible {label} in indexed source: {name}")
    if problems:
        raise SystemExit("\n".join(problems))
    print(f"PASS: {len(names)} tracked source files; business/runtime paths excluded; no matched credential patterns.")


if __name__ == "__main__":
    main()
