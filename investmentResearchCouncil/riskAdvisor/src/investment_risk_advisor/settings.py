from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        case_sensitive=False,
        extra='ignore',
        populate_by_name=True,
    )

    project_root: Path = Field(default=Path('.'))
    backend_base_url: str = Field(
        default='http://127.0.0.1:8000',
        validation_alias='COUNCIL_BACKEND_BASE_URL',
    )
    db_path: Path = Field(
        default=Path('./data/risk_advisor.sqlite3'),
        validation_alias='RISK_ADVISOR_DB_PATH',
    )
    analysis_currency: str = Field(
        default='INR',
        validation_alias='RISK_ANALYSIS_CURRENCY',
    )
    native_currency_view: bool = Field(
        default=True,
        validation_alias='RISK_NATIVE_CURRENCY_VIEW',
    )
    annual_risk_free_rate: float = Field(
        default=0.06,
        ge=-0.5,
        le=1.0,
        validation_alias='RISK_ANNUAL_RISK_FREE_RATE',
    )
    max_concurrency: int = Field(
        default=4,
        ge=1,
        le=20,
        validation_alias='RISK_MAX_CONCURRENCY',
    )
    request_timeout_seconds: float = Field(
        default=120.0,
        ge=5.0,
        le=600.0,
        validation_alias='RISK_REQUEST_TIMEOUT_SECONDS',
    )
    min_observations: int = Field(
        default=60,
        ge=20,
        validation_alias='RISK_MIN_OBSERVATIONS',
    )
    stale_after_days: int = Field(
        default=10,
        ge=1,
        le=90,
        validation_alias='RISK_STALE_AFTER_DAYS',
    )

    # Exactly one inference backend is active for both Hermes profiles.
    use_local_model: bool = Field(
        default=True,
        validation_alias='USE_LOCAL_MODEL',
    )
    use_gemini: bool = Field(
        default=False,
        validation_alias='USE_GEMINI',
    )
    use_openrouter: bool = Field(
        default=False,
        validation_alias='USE_OPENROUTER',
    )

    ollama_base_url: str = Field(
        default='http://127.0.0.1:11434/v1',
        validation_alias='OLLAMA_BASE_URL',
    )
    ollama_model: str = Field(
        default='llama3.2:1b',
        validation_alias='OLLAMA_MODEL',
    )
    ollama_context_length: int = Field(
        default=8192,
        ge=2048,
        le=262144,
        validation_alias='OLLAMA_CONTEXT_LENGTH',
    )
    local_advisor_input_token_limit: int = Field(
        default=3000,
        ge=1000,
        le=32000,
        validation_alias='LOCAL_ADVISOR_INPUT_TOKEN_LIMIT',
    )
    local_debate_input_token_limit: int = Field(
        default=2200,
        ge=800,
        le=24000,
        validation_alias='LOCAL_DEBATE_INPUT_TOKEN_LIMIT',
    )
    gemini_model: str = Field(
        default='gemini-3.1-flash-lite',
        validation_alias='GEMINI_MODEL',
    )
    openrouter_model: str = Field(
        default='openrouter/free',
        validation_alias='OPENROUTER_MODEL',
    )

    # Bounded cross-provider fallback. No same-model retry is performed.
    gemini_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices('GEMINI_API_KEY', 'GOOGLE_API_KEY'),
    )
    gemini_free_models: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            'gemini-3.1-flash-lite',
            'gemini-3.5-flash',
        ],
        validation_alias='GEMINI_FREE_MODELS',
    )
    gemini_max_output_tokens: int = Field(
        default=1600,
        ge=300,
        le=5000,
        validation_alias='GEMINI_MAX_OUTPUT_TOKENS',
    )
    gemini_thinking_level: str = Field(
        default='minimal',
        validation_alias='GEMINI_THINKING_LEVEL',
    )
    gemini_request_timeout_seconds: float = Field(
        default=120.0,
        ge=10.0,
        le=600.0,
        validation_alias='GEMINI_REQUEST_TIMEOUT_SECONDS',
    )
    gemini_daily_request_budget: int = Field(
        default=8,
        ge=0,
        le=1000,
        validation_alias='GEMINI_DAILY_REQUEST_BUDGET',
    )

    openrouter_api_key: str | None = Field(
        default=None,
        validation_alias='OPENROUTER_API_KEY',
    )
    openrouter_base_url: str = Field(
        default='https://openrouter.ai/api/v1',
        validation_alias='OPENROUTER_BASE_URL',
    )
    openrouter_debate_model: str = Field(
        default='google/gemma-4-31b-it:free',
        validation_alias='OPENROUTER_DEBATE_MODEL',
    )
    openrouter_max_output_tokens: int = Field(
        default=1200,
        ge=300,
        le=4000,
        validation_alias='OPENROUTER_MAX_OUTPUT_TOKENS',
    )
    openrouter_request_timeout_seconds: float = Field(
        default=120.0,
        ge=10.0,
        le=600.0,
        validation_alias='OPENROUTER_REQUEST_TIMEOUT_SECONDS',
    )
    openrouter_connect_timeout_seconds: float = Field(
        default=20.0,
        ge=3.0,
        le=120.0,
        validation_alias='OPENROUTER_CONNECT_TIMEOUT_SECONDS',
    )
    openrouter_trust_env: bool = Field(
        default=False,
        validation_alias='OPENROUTER_TRUST_ENV',
    )
    openrouter_daily_request_budget: int = Field(
        default=8,
        ge=0,
        le=1000,
        validation_alias='OPENROUTER_DAILY_REQUEST_BUDGET',
    )
    openrouter_http_referer: str = Field(
        default='https://github.com/rohan-mn/investmentAgent',
        validation_alias='OPENROUTER_HTTP_REFERER',
    )
    openrouter_app_title: str = Field(
        default='investmentAgent Debate Agent',
        validation_alias='OPENROUTER_APP_TITLE',
    )

    debate_provider: str = Field(
        default='openrouter',
        validation_alias='DEBATE_PROVIDER',
    )
    debate_gemini_model: str = Field(
        default='gemini-3.1-flash-lite',
        validation_alias='DEBATE_GEMINI_MODEL',
    )
    advisor_input_token_limit: int = Field(
        default=12000,
        ge=3000,
        le=100000,
        validation_alias='ADVISOR_INPUT_TOKEN_LIMIT',
    )
    debate_input_token_limit: int = Field(
        default=7000,
        ge=2000,
        le=50000,
        validation_alias='DEBATE_INPUT_TOKEN_LIMIT',
    )
    budget_timezone: str = Field(
        default='Asia/Kolkata',
        validation_alias='LLM_BUDGET_TIMEZONE',
    )

    advisor_model_chain: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            'gemini:gemini-3.1-flash-lite',
            'gemini:gemini-3.5-flash',
            'openrouter:openrouter/free',
        ],
        validation_alias='ADVISOR_MODEL_CHAIN',
    )
    debate_model_chain: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            'openrouter:google/gemma-4-31b-it:free',
            'gemini:gemini-3.1-flash-lite',
            'openrouter:openrouter/free',
        ],
        validation_alias='DEBATE_MODEL_CHAIN',
    )
    llm_max_attempts_per_stage: int = Field(
        default=3,
        ge=1,
        le=6,
        validation_alias='LLM_MAX_ATTEMPTS_PER_STAGE',
    )


    # Hermes Kanban orchestration: the two named Hermes profiles are the agents.
    hermes_executable: str = Field(
        default='hermes',
        validation_alias='HERMES_EXECUTABLE',
    )
    hermes_board: str = Field(
        default='investment-council',
        validation_alias='HERMES_COUNCIL_BOARD',
    )
    hermes_advisor_profile: str = Field(
        default='investment-advisor',
        validation_alias='HERMES_ADVISOR_PROFILE',
    )
    hermes_debate_profile: str = Field(
        default='anti-confirmation-bias',
        validation_alias='HERMES_DEBATE_PROFILE',
    )
    local_hermes_daily_budget: int = Field(
        default=100,
        ge=1,
        le=10000,
        validation_alias='LOCAL_HERMES_DAILY_BUDGET',
    )
    hermes_advisor_daily_budget: int = Field(
        default=2,
        ge=1,
        le=20,
        validation_alias='HERMES_ADVISOR_DAILY_BUDGET',
    )
    hermes_debate_daily_budget: int = Field(
        default=2,
        ge=1,
        le=20,
        validation_alias='HERMES_DEBATE_DAILY_BUDGET',
    )
    hermes_execution_mode: str = Field(
        default='query',
        validation_alias='HERMES_EXECUTION_MODE',
    )
    hermes_kanban_max_retries: int = Field(
        default=1,
        ge=1,
        le=3,
        validation_alias='HERMES_KANBAN_MAX_RETRIES',
    )
    hermes_task_timeout_seconds: int = Field(
        default=600,
        ge=60,
        le=3600,
        validation_alias='HERMES_TASK_TIMEOUT_SECONDS',
    )
    hermes_poll_interval_seconds: float = Field(
        default=2.0,
        ge=0.5,
        le=30.0,
        validation_alias='HERMES_POLL_INTERVAL_SECONDS',
    )
    hermes_workspace_root: Path = Field(
        default=Path('./data/hermes_runs'),
        validation_alias='HERMES_WORKSPACE_ROOT',
    )

    api_host: str = Field(
        default='127.0.0.1',
        validation_alias='RISK_ADVISOR_API_HOST',
    )
    api_port: int = Field(
        default=8010,
        ge=1,
        le=65535,
        validation_alias='RISK_ADVISOR_API_PORT',
    )
    frontend_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ['http://localhost:3000', 'http://127.0.0.1:3000'],
        validation_alias='RISK_ADVISOR_FRONTEND_ORIGINS',
    )

    @model_validator(mode='after')
    def exactly_one_model_backend(self):
        enabled = [
            name
            for name, active in (
                ('local', self.use_local_model),
                ('gemini', self.use_gemini),
                ('openrouter', self.use_openrouter),
            )
            if active
        ]
        if len(enabled) != 1:
            raise ValueError(
                'Exactly one of USE_LOCAL_MODEL, USE_GEMINI, and '
                'USE_OPENROUTER must be true'
            )
        if self.use_local_model and not self.ollama_model.strip():
            raise ValueError('OLLAMA_MODEL cannot be empty in local mode')
        if self.use_gemini and not self.gemini_api_key:
            raise ValueError('GEMINI_API_KEY is required when USE_GEMINI=true')
        if self.use_openrouter and not self.openrouter_api_key:
            raise ValueError(
                'OPENROUTER_API_KEY is required when USE_OPENROUTER=true'
            )
        return self

    @field_validator(
        'gemini_free_models',
        'frontend_origins',
        'advisor_model_chain',
        'debate_model_chain',
        mode='before',
    )
    @classmethod
    def parse_list(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith('['):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError('JSON list setting must be an array')
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in raw.split(',') if item.strip()]
        return value

    @field_validator('gemini_free_models')
    @classmethod
    def at_least_one_gemini_model(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError('Configure at least one GEMINI_FREE_MODELS model')
        return list(dict.fromkeys(value))

    @field_validator('advisor_model_chain', 'debate_model_chain')
    @classmethod
    def valid_model_chain(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError('Model fallback chain cannot be empty')
        normalized: list[str] = []
        for item in value:
            provider, separator, model = item.partition(':')
            provider = provider.strip().lower()
            model = model.strip()
            if not separator or provider not in {'gemini', 'openrouter'} or not model:
                raise ValueError(
                    'Model routes must use provider:model with provider gemini '
                    f'or openrouter. Invalid route: {item!r}'
                )
            route = f'{provider}:{model}'
            if route not in normalized:
                normalized.append(route)
        return normalized

    @field_validator('hermes_execution_mode')
    @classmethod
    def valid_hermes_execution_mode(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {'query', 'dispatcher'}:
            raise ValueError('HERMES_EXECUTION_MODE must be query or dispatcher')
        return value

    @field_validator('analysis_currency')
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        value = value.upper().strip()
        if value not in {'INR', 'USD'}:
            raise ValueError('analysis currency must be INR or USD')
        return value

    @field_validator('debate_provider')
    @classmethod
    def valid_debate_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {'openrouter', 'gemini'}:
            raise ValueError('DEBATE_PROVIDER must be openrouter or gemini')
        return value

    @property
    def active_model_backend(self) -> str:
        if self.use_local_model:
            return 'ollama'
        if self.use_gemini:
            return 'gemini'
        return 'openrouter'

    @property
    def active_model_name(self) -> str:
        if self.use_local_model:
            return self.ollama_model
        if self.use_gemini:
            return self.gemini_model
        return self.openrouter_model

    @property
    def effective_hermes_advisor_daily_budget(self) -> int:
        if self.use_local_model:
            return self.local_hermes_daily_budget
        return self.hermes_advisor_daily_budget

    @property
    def effective_hermes_debate_daily_budget(self) -> int:
        if self.use_local_model:
            return self.local_hermes_daily_budget
        return self.hermes_debate_daily_budget

    @property
    def effective_advisor_input_token_limit(self) -> int:
        if self.use_local_model:
            return min(
                self.advisor_input_token_limit,
                self.local_advisor_input_token_limit,
            )
        return self.advisor_input_token_limit

    @property
    def effective_debate_input_token_limit(self) -> int:
        if self.use_local_model:
            return min(
                self.debate_input_token_limit,
                self.local_debate_input_token_limit,
            )
        return self.debate_input_token_limit

    @property
    def config_dir(self) -> Path:
        return self.project_root.resolve() / 'config'

    @property
    def knowledge_dir(self) -> Path:
        return self.project_root.resolve() / 'knowledge'

    @property
    def risk_policy_path(self) -> Path:
        return self.config_dir / 'risk_policy.json'

    @property
    def benchmark_proxies_path(self) -> Path:
        return self.config_dir / 'benchmark_proxies.json'

    @property
    def advisor_models_path(self) -> Path:
        return self.config_dir / 'advisor_models.json'


    @property
    def fund_research_profiles_path(self) -> Path:
        return self.config_dir / 'fund_research_profiles.json'

    @property
    def principles_path(self) -> Path:
        return self.knowledge_dir / 'principles.json'

    def prepare(self) -> None:
        self.project_root = self.project_root.expanduser().resolve()
        self.db_path = self.db_path.expanduser()
        if not self.db_path.is_absolute():
            self.db_path = (self.project_root / self.db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.hermes_workspace_root = self.hermes_workspace_root.expanduser()
        if not self.hermes_workspace_root.is_absolute():
            self.hermes_workspace_root = (
                self.project_root / self.hermes_workspace_root
            ).resolve()
        self.hermes_workspace_root.mkdir(parents=True, exist_ok=True)

    @classmethod
    def load(cls) -> 'Settings':
        default_root = Path(__file__).resolve().parents[2]
        root = Path(
            os.environ.get('RISK_ADVISOR_ROOT', str(default_root))
        ).expanduser().resolve()
        env_file = root / '.env'
        settings = cls(
            project_root=root,
            _env_file=env_file if env_file.exists() else None,
        )
        settings.prepare()
        return settings
