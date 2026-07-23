from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path


PROFILE = "tax-savings-advisor"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create/refresh the Hermes tax-savings-advisor profile and skill."
    )
    parser.add_argument(
        "--hermes-home",
        type=Path,
        default=Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")),
    )
    parser.add_argument("--hermes-binary", default="hermes")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    profile_source = project_root / "hermes/profiles" / PROFILE / "SOUL.md"
    skill_source = project_root / "hermes/skills" / PROFILE / "SKILL.md"
    profile_home = args.hermes_home / "profiles" / PROFILE

    if not profile_home.exists():
        command = [args.hermes_binary, "profile", "create", PROFILE, "--clone"]
        try:
            completed = subprocess.run(command, check=False, text=True, capture_output=True)
        except FileNotFoundError as exc:
            raise SystemExit(
                f"Hermes binary {args.hermes_binary!r} was not found. Install Hermes first."
            ) from exc
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise SystemExit(f"Could not create Hermes profile: {detail}")

    profile_home.mkdir(parents=True, exist_ok=True)
    skill_target = profile_home / "skills" / PROFILE
    skill_target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(profile_source, profile_home / "SOUL.md")
    shutil.copy2(skill_source, skill_target / "SKILL.md")

    print(f"Installed Hermes profile: {PROFILE}")
    print(f"Profile home: {profile_home}")
    print(f'Test with: {args.hermes_binary} -p {PROFILE} -z "Return exactly: {{\"status\":\"ok\"}}"')


if __name__ == "__main__":
    main()
