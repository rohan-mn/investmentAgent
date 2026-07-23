#!/usr/bin/env python3
"""Apply the v0.2.1 Tax Planner payload-schema hotfix."""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

BUNDLE_ROOT = Path(__file__).resolve().parents[1]
SOURCE = BUNDLE_ROOT / "frontend" / "components" / "TaxPlanner.tsx"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path, help="Path to the investmentAgent repository root")
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()
    target = repo / "frontend" / "components" / "TaxPlanner.tsx"

    if not target.exists():
        print(f"TaxPlanner.tsx not found at {target}", file=sys.stderr)
        return 2

    backup = target.with_name(
        f"TaxPlanner.tsx.backup-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}"
    )
    shutil.copy2(target, backup)
    shutil.copy2(SOURCE, target)

    print("Tax Planner payload-schema hotfix applied.")
    print(f"Backup: {backup}")
    print("Restart the Next.js dev server and hard-refresh /tax-planner.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
