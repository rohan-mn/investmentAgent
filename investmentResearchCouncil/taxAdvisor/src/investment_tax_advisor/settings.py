from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DATA = Path(__file__).resolve().parent / "data"


def _source_or_packaged(relative: str) -> Path:
    source_path = PACKAGE_ROOT / relative
    return source_path if source_path.exists() else PACKAGE_DATA / Path(relative).relative_to("config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TAX_", env_file=".env", extra="ignore")

    rules_path: Path = _source_or_packaged("config/tax_rules/india_tax_year_2026_27.json")
    instrument_profiles_path: Path = _source_or_packaged("config/instrument_tax_profiles.json")
    hermes_binary: str = "hermes"
    hermes_profile: str = "tax-savings-advisor"
    hermes_timeout_seconds: int = 180
    hermes_max_context_chars: int = 45_000
    api_host: str = "127.0.0.1"
    api_port: int = 8011
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
