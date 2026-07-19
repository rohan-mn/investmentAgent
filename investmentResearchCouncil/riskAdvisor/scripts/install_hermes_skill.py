from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


def hermes_home(profile: str) -> Path:
    explicit = os.environ.get("HERMES_HOME")
    if explicit:
        base = Path(explicit).expanduser()
        if profile == "default":
            return base
        return base / "profiles" / profile

    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            raise RuntimeError("LOCALAPPDATA is not set")
        base = Path(local) / "hermes"
    else:
        base = Path.home() / ".hermes"

    return base if profile == "default" else base / "profiles" / profile


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default="investment-advisor")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source = project_root / "hermes" / "skills" / "investment-advisor"
    profile_root = hermes_home(args.profile)
    target = profile_root / "skills" / "investment-advisor"

    if not profile_root.exists():
        raise SystemExit(
            f"Hermes profile does not exist: {profile_root}\n"
            f"Create it first with: hermes profile create {args.profile} --clone"
        )

    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target)

    print(f"Installed skill: {target}")
    print("Configure the profile with: hermes -p investment-advisor model")
    print(f"Set terminal.cwd to: {project_root.as_posix()}")


if __name__ == "__main__":
    main()
