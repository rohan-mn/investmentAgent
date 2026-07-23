#!/usr/bin/env python3
"""Apply the complete tax-advisor backend and frontend integration to investmentAgent."""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

BUNDLE_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_FILES = [
    Path("app/tax-planner/page.tsx"),
    Path("components/TaxPlanner.tsx"),
    Path("components/TaxPlanner.module.css"),
    Path("components/TaxPlannerLauncher.tsx"),
    Path("components/TaxPlannerLauncher.module.css"),
    Path("lib/tax-api.ts"),
    Path("lib/tax-types.ts"),
]
ENV_LINE = "NEXT_PUBLIC_TAX_API_BASE_URL=http://127.0.0.1:8011"


def backup_path(source: Path, repo: Path, backup_root: Path) -> None:
    if not source.exists():
        return
    relative = source.relative_to(repo)
    target = backup_root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target, dirs_exist_ok=True)
    else:
        shutil.copy2(source, target)


def patch_home_page(page_path: Path) -> None:
    text = page_path.read_text(encoding="utf-8")
    import_line = "import { TaxPlannerLauncher } from '@/components/TaxPlannerLauncher';"

    if import_line not in text:
        council_import = "import { CouncilLauncher } from '@/components/CouncilLauncher';"
        if council_import in text:
            text = text.replace(council_import, council_import + "\n" + import_line, 1)
        else:
            text = import_line + "\n" + text

    if "<TaxPlannerLauncher />" not in text:
        if "<CouncilLauncher />" in text:
            text = text.replace(
                "<CouncilLauncher />",
                "<TaxPlannerLauncher />\n      <CouncilLauncher />",
                1,
            )
        elif "</>" in text:
            text = text.replace("</>", "  <TaxPlannerLauncher />\n    </>", 1)
        else:
            raise RuntimeError(
                "Could not identify a safe insertion point in frontend/app/page.tsx. "
                "The backup has been retained; add <TaxPlannerLauncher /> manually."
            )

    page_path.write_text(text, encoding="utf-8")


def append_env_line(path: Path) -> None:
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if "NEXT_PUBLIC_TAX_API_BASE_URL=" in existing:
        return
    suffix = "" if not existing or existing.endswith("\n") else "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(existing + suffix + ENV_LINE + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path, help="Path to the investmentAgent repository root")
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()

    required = [repo / "frontend" / "app" / "page.tsx", repo / "investmentResearchCouncil"]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        print("Not a compatible investmentAgent checkout; missing:", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        return 2

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_root = repo / f".tax-integration-backup-{timestamp}"
    backup_root.mkdir(parents=True, exist_ok=False)

    backend_target = repo / "investmentResearchCouncil" / "taxAdvisor"
    home_page = repo / "frontend" / "app" / "page.tsx"
    backup_path(backend_target, repo, backup_root)
    backup_path(home_page, repo, backup_root)
    for relative in FRONTEND_FILES:
        backup_path(repo / "frontend" / relative, repo, backup_root)
    for env_name in (".env.local.example", ".env.local"):
        backup_path(repo / "frontend" / env_name, repo, backup_root)

    shutil.copytree(
        BUNDLE_ROOT / "investmentResearchCouncil" / "taxAdvisor",
        backend_target,
        dirs_exist_ok=True,
    )

    for relative in FRONTEND_FILES:
        source = BUNDLE_ROOT / "frontend" / relative
        target = repo / "frontend" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    patch_home_page(home_page)
    append_env_line(repo / "frontend" / ".env.local.example")
    if (repo / "frontend" / ".env.local").exists():
        append_env_line(repo / "frontend" / ".env.local")

    print("Complete tax integration applied.")
    print(f"Backup: {backup_root}")
    print("Next:")
    print("  1. cd investmentResearchCouncil/taxAdvisor")
    print('  2. python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"')
    print("  3. python scripts/install_hermes_tax_profile.py && pytest")
    print("  4. uvicorn investment_tax_advisor.api:app --host 127.0.0.1 --port 8011 --reload")
    print("  5. cd ../../frontend && npm run dev")
    print("  6. Open http://127.0.0.1:3000/tax-planner")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
