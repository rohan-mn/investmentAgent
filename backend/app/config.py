from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or .env."""

    app_name: str = "Unified Funds API"
    app_version: str = "1.1.0"
    debug: bool = False
    api_prefix: str = "/api/v1"

    mfapi_base_url: str = "https://api.mfapi.in"
    request_timeout_seconds: float = Field(default=30.0, gt=0)
    cache_ttl_seconds: int = Field(default=900, ge=0)


    # Comma-separated origins. Use * only for local development.
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        values = [item.strip() for item in self.cors_origins.split(",")]
        return [item for item in values if item]


@lru_cache
def get_settings() -> Settings:
    return Settings()
