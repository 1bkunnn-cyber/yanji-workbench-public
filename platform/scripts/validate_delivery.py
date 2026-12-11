"""Usage: python scripts/validate_delivery.py path/to/delivery.zip (offline, read-only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delivery_validation import validate_delivery


def main() -> int:
    parser = argparse.ArgumentParser(description="离线校验研集交付包，不解压、不联网、不写运行库")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    report = validate_delivery(args.archive)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
