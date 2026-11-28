"""Explicit CLI for dry-run or isolated/target V0.4 workspace migration."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from migrations.supply_v04 import migrate_workspace


def main() -> None:
    parser = argparse.ArgumentParser(description="Traceable V0.3 -> V0.4 workspace migration")
    parser.add_argument("--source", required=True, help="Source workspace data root containing workspace.sqlite")
    parser.add_argument("--target", required=True, help="Isolated target data root")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Simulate migration in memory without writing files (default)")
    mode.add_argument("--apply", action="store_true", help="Execute migration into --target directory")
    args = parser.parse_args()

    dry_run = not args.apply
    report = migrate_workspace(Path(args.source), Path(args.target), dry_run=dry_run)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["hash_mismatches"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
