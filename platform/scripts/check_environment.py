"""Check the selected source interpreter against the published runtime pins."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

errors = []
for line in (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8").splitlines():
    if not line.strip() or line.lstrip().startswith(("#", "-c ")):
        continue
    name, expected = line.split("==", 1)
    try:
        actual = version(name)
    except PackageNotFoundError:
        actual = "missing"
    if actual != expected:
        errors.append(f"{name}: {actual}; expected {expected}")
for error in errors:
    print(error)
raise SystemExit(1 if errors else 0)
