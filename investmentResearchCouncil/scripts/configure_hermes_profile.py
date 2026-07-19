from __future__ import annotations

import argparse
import asyncio
import os
import shutil
from pathlib import Path

import yaml

from investment_research_council.news_finder.model_router import (
    FreeModelCatalog,
)
from investment_research_council.news_finder.repository import (
    NewsRepository,
)
from investment_research_council.settings import Settings


PRIORITY_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3-super-120b-a12b:free",
    "google/gemma-4-31b-it:free",
]


def get_hermes_home() -> Path:
    explicit_home = os.environ.get("HERMES_HOME")

    if explicit_home:
        return Path(explicit_home).expanduser().resolve()

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")

        if not local_app_data:
            raise RuntimeError(
                "LOCALAPPDATA is not defined on this Windows system"
            )

        return Path(local_app_data) / "hermes"

    return Path.home() / ".hermes"


async def get_ordered_free_models(
    settings: Settings,
    repository: NewsRepository,
) -> list[str]:
    catalog = FreeModelCatalog(
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        repository=repository,
        parameter_overrides_path=(
            settings.parameter_overrides_path
        ),
        timeout_seconds=settings.openrouter_timeout_seconds,
    )

    try:
        ranked_models = await catalog.ranked()
    finally:
        await catalog.close()

    available_ids = [model.id for model in ranked_models]
    available_set = set(available_ids)

    ordered_ids = [
        model_id
        for model_id in PRIORITY_MODELS
        if model_id in available_set
    ]

    ordered_ids.extend(
        model_id
        for model_id in available_ids
        if model_id not in ordered_ids
    )

    missing_priority_models = [
        model_id
        for model_id in PRIORITY_MODELS
        if model_id not in available_set
    ]

    for model_id in missing_priority_models:
        print(
            "Warning: priority model is not currently present "
            f"in OpenRouter's free catalogue: {model_id}"
        )

    if not ordered_ids:
        raise RuntimeError(
            "OpenRouter returned no zero-priced text models"
        )

    return ordered_ids


async def configure(profile: str) -> None:
    settings = Settings()
    settings.prepare_paths()

    project_root = settings.root.resolve()
    repository = NewsRepository(settings.db_path)
    ordered_models = await get_ordered_free_models(
        settings,
        repository,
    )

    hermes_home = get_hermes_home()
    profile_root = hermes_home / "profiles" / profile
    config_path = profile_root / "config.yaml"

    if not config_path.exists():
        raise FileNotFoundError(
            f"Hermes profile config was not found: {config_path}"
        )

    config = (
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
        or {}
    )

    existing_model = config.get("model")
    if not isinstance(existing_model, dict):
        existing_model = {}

    config["model"] = {
        **existing_model,
        "provider": "openrouter",
        "default": ordered_models[0],
        "base_url": "",
        "api_mode": "chat_completions",
    }

    config["fallback_providers"] = [
        {
            "provider": "openrouter",
            "model": model_id,
        }
        for model_id in ordered_models[1:]
    ]

    # Force existing auxiliary LLM jobs to use the free main model.
    auxiliary = config.setdefault("auxiliary", {})

    known_text_tasks = {
        "compression",
        "web_extract",
        "title_generation",
        "approval",
        "skills_hub",
        "mcp",
    }

    for task_name in set(auxiliary) | known_text_tasks:
        task_config = auxiliary.setdefault(task_name, {})

        if not isinstance(task_config, dict):
            task_config = {}
            auxiliary[task_name] = task_config

        task_config["provider"] = "main"
        task_config["model"] = ""
        task_config["base_url"] = ""
        task_config["api_key"] = ""
        task_config.pop("fallback_chain", None)

    terminal = config.setdefault("terminal", {})
    terminal["backend"] = "local"
    terminal["cwd"] = project_root.as_posix()

    skills = config.setdefault("skills", {})
    skill_config = skills.setdefault("config", {})
    council_config = skill_config.setdefault(
        "investment_research_council",
        {},
    )
    council_config["project_root"] = project_root.as_posix()

    config_path.write_text(
        yaml.safe_dump(
            config,
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    skill_source = (
        project_root
        / "hermes"
        / "skills"
        / "news-finder"
    )
    skill_target = (
        profile_root
        / "skills"
        / "news-finder"
    )

    if not skill_source.exists():
        raise FileNotFoundError(
            f"News Finder skill was not found: {skill_source}"
        )

    if skill_target.exists():
        shutil.rmtree(skill_target)

    skill_target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    shutil.copytree(skill_source, skill_target)

    print(f"Hermes home: {hermes_home}")
    print(f"Profile: {profile_root}")
    print(f"Primary model: {ordered_models[0]}")
    print(f"Free fallbacks configured: {len(ordered_models) - 1}")
    print(f"Skill installed: {skill_target}")
    print(f"Working directory: {project_root}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profile",
        default="news-researcher",
    )
    args = parser.parse_args()

    asyncio.run(configure(args.profile))


if __name__ == "__main__":
    main()