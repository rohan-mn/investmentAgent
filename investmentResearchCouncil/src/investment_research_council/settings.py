from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    root: Path = Field(default=Path("."), validation_alias="COUNCIL_ROOT")
    backend_base_url: str = Field(
        default="http://127.0.0.1:8000",
        validation_alias="COUNCIL_BACKEND_BASE_URL",
    )
    db_path: Path = Field(
        default=Path("./data/news_finder.sqlite3"),
        validation_alias="COUNCIL_DB_PATH",
    )

    openrouter_api_key: str = Field(
        validation_alias=AliasChoices(
            "OPENROUTER_API_KEY",
            "COUNCIL_OPENROUTER_API_KEY",
        )
    )
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_http_referer: str = Field(
        default="https://github.com/rohan-mn/investmentAgent",
        validation_alias="OPENROUTER_HTTP_REFERER",
    )
    openrouter_app_title: str = Field(
        default="investmentAgent Research Council",
        validation_alias="OPENROUTER_APP_TITLE",
    )
    openrouter_timeout_seconds: float = Field(
        default=180.0,
        validation_alias="COUNCIL_OPENROUTER_TIMEOUT_SECONDS",
    )

    lookback_hours: int = Field(
        default=24,
        ge=1,
        le=24 * 30,
        validation_alias="COUNCIL_LOOKBACK_HOURS",
    )
    max_candidates_per_query: int = Field(
        default=20,
        ge=1,
        le=250,
        validation_alias="COUNCIL_MAX_CANDIDATES_PER_QUERY",
    )
    max_articles_per_run: int = Field(
        default=50,
        ge=1,
        le=500,
        validation_alias="COUNCIL_MAX_ARTICLES_PER_RUN",
    )
    max_concurrent_fetches: int = Field(
        default=1,
        ge=1,
        le=30,
        validation_alias="COUNCIL_MAX_CONCURRENT_FETCHES",
    )
    min_article_chars: int = Field(
        default=500,
        ge=100,
        validation_alias="COUNCIL_MIN_ARTICLE_CHARS",
    )
    article_max_chars_for_llm: int = Field(
        default=60_000,
        ge=5_000,
        validation_alias="COUNCIL_ARTICLE_MAX_CHARS_FOR_LLM",
    )
    relevance_threshold: float = Field(
        default=0.55,
        ge=0.0,
        le=1.0,
        validation_alias="COUNCIL_RELEVANCE_THRESHOLD",
    )
    model_batch_size: int = Field(
        default=8,
        ge=1,
        le=50,
        validation_alias="COUNCIL_MODEL_BATCH_SIZE",
    )
    model_failure_cooldown_minutes: int = Field(
        default=15,
        ge=1,
        le=24 * 60,
        validation_alias="COUNCIL_MODEL_FAILURE_COOLDOWN_MINUTES",
    )

    enable_gdelt: bool = Field(
        default=False,
        validation_alias="COUNCIL_ENABLE_GDELT",
    )
    gdelt_request_delay_seconds: float = Field(
        default=5.0,
        ge=0.5,
        le=60.0,
        validation_alias="COUNCIL_GDELT_REQUEST_DELAY_SECONDS",
    )
    gdelt_max_retries: int = Field(
        default=2,
        ge=0,
        le=10,
        validation_alias="COUNCIL_GDELT_MAX_RETRIES",
    )

    direct_source_max_concurrency: int = Field(
        default=4,
        ge=1,
        le=20,
        validation_alias="COUNCIL_DIRECT_SOURCE_MAX_CONCURRENCY",
    )
    direct_source_timeout_seconds: float = Field(
        default=45.0,
        ge=5.0,
        le=180.0,
        validation_alias="COUNCIL_DIRECT_SOURCE_TIMEOUT_SECONDS",
    )

    @property
    def config_dir(self) -> Path:
        return self.root.resolve() / "config"

    @property
    def trusted_sources_path(self) -> Path:
        return self.config_dir / "trusted_sources.json"

    @property
    def alias_overrides_path(self) -> Path:
        return self.config_dir / "fund_alias_overrides.json"

    @property
    def parameter_overrides_path(self) -> Path:
        return self.config_dir / "model_parameter_overrides.json"

    def prepare_paths(self) -> None:
        self.db_path = self.db_path.expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
