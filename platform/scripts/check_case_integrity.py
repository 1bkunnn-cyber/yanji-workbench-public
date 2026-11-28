"""Read-only check: sources still match imported hashes; preview references exist."""
import hashlib
import json
import sqlite3
from pathlib import Path

database = Path(__file__).resolve().parents[1] / "data" / "workspace.sqlite"
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as connection:
    connection.row_factory = sqlite3.Row
    assets = connection.execute("SELECT * FROM assets").fetchall()
    pages = connection.execute("SELECT * FROM pages").fetchall()
    annotated = connection.execute("SELECT count(*) FROM assets WHERE revision>0").fetchone()[0]
failures = []
for asset in assets:
    source = Path(asset["storage_path"])
    if not source.is_file():
        failures.append(asset["relative_path"] + ": missing")
        continue
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != asset["sha256"]:
        failures.append(asset["relative_path"] + ": changed")
for page in pages:
    if not Path(page["preview_path"]).is_file():
        failures.append(page["id"] + ": preview missing")
print(json.dumps({"originals_checked": len(assets), "previews_checked": len(pages), "human_records": annotated, "failures": failures}, ensure_ascii=False, indent=2))
raise SystemExit(1 if failures else 0)
