#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(
        os.environ.get(
            "INVESTMENT_COUNCIL_ROOT",
            Path.home() / "investmentAgent" / "investmentResearchCouncil",
        )
    ).expanduser()

    command = [
        str(project_root / ".venv" / "bin" / "council-news"),
        "run",
    ]
    result = subprocess.run(
        command,
        cwd=project_root,
        text=True,
        capture_output=True,
        check=False,
        env=os.environ.copy(),
    )

    if result.returncode != 0:
        sys.stderr.write(result.stderr or result.stdout)
        return result.returncode

    # Hermes script-only cron delivers non-empty stdout. This is intentionally
    # concise; the complete evidence remains in SQLite.
    print(result.stdout.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
