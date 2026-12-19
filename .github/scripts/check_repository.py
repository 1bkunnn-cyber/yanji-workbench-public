"""Check the Git index without printing possible secret values or business content."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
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
    if name.startswith(".github/"):
        return name == ".github/CODEOWNERS" or p.suffix in {".yml", ".md", ".py"}
    return name in {
        ".gitattributes",
        ".gitignore",
        "README.md",
        "docs/build.md",
        "docs/releases.md",
        "src/assets/tutorial.mp4",
        "src/assets/yanji.ico",
        "src/backend/blend_worker.py",
        "src/backend/checks.py",
        "src/backend/docling_worker.py",
        "src/backend/evidence.py",
        "src/backend/local.py",
        "src/backend/migrate.py",
        "src/backend/office_canvas.py",
        "src/backend/requirements.txt",
        "src/backend/service.py",
        "src/backend/sessions.py",
        "src/backend/verification.py",
        "src/desktop/Entry.cs",
        "src/desktop/build.ps1",
        "src/desktop/files.json",
        "src/frontend/comparison.css",
        "src/frontend/comparison.js",
        "src/frontend/discovery.css",
        "src/frontend/discovery.js",
        "src/frontend/evidence.css",
        "src/frontend/evidence.js",
        "src/frontend/expression.css",
        "src/frontend/expression.js",
        "src/frontend/handoff.css",
        "src/frontend/handoff.js",
        "src/frontend/home.css",
        "src/frontend/home.js",
        "src/frontend/index.html",
        "src/frontend/package-lock.json",
        "src/frontend/package.json",
        "src/frontend/persist.js",
        "src/frontend/verification.css",
        "src/frontend/verification.js",
    }


def main() -> None:
    names = [n.decode("utf-8") for n in git("ls-files", "-z").split(b"\0") if n]
    if not names:
        raise SystemExit("No indexed source files found. Stage the intended source before checking.")
    problems = []
    for name in names:
        if not allowed(name):
            problems.append(f"Excluded path indexed: {name}")
            continue
        content = git("show", ":" + name)
        if name == "src/assets/tutorial.mp4":
            import hashlib
            if hashlib.sha256(content).hexdigest() != "fe9472d1f72568e9c9f87406ec8abc0499d7e338f327325da28da29837089551":
                problems.append("Review authorization for changed tutorial media")
        if name == "src/frontend/index.html":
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
