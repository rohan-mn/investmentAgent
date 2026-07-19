from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from investment_risk_advisor.llm_budget import request_date
from investment_risk_advisor.model_errors import ProviderRequestError
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


T = TypeVar('T', bound=BaseModel)


def _status_code(exc: Exception) -> int | None:
    for name in ('code', 'status_code'):
        value = getattr(exc, name, None)
        if isinstance(value, int):
            return value
    text = str(exc)
    for candidate in (429, 401, 403, 500, 502, 503, 504):
        if str(candidate) in text:
            return candidate
    return None


class GeminiFreeTierClient:
    """One explicit Gemini model attempt. Cross-model fallback lives elsewhere."""

    def __init__(self, settings: Settings, repository: Repository) -> None:
        if not settings.use_gemini:
            raise ValueError(
                'Gemini is disabled by the active provider switch. '
                'Set USE_GEMINI=true and the other provider switches=false.'
            )
        if not settings.gemini_api_key:
            raise ValueError('GEMINI_API_KEY or GOOGLE_API_KEY is required')
        self.settings = settings
        self.repository = repository
        self.allowed = json.loads(
            settings.advisor_models_path.read_text(encoding='utf-8')
        )['allowed_gemini_models']
        self.model = settings.gemini_free_models[0]
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=int(settings.gemini_request_timeout_seconds * 1000)
            ),
        )

    def generate(
        self,
        *,
        prompt: str,
        system_instruction: str,
        schema: type[T],
        purpose: str,
        estimated_input_tokens: int,
        model_override: str | None = None,
    ) -> tuple[T, str, dict]:
        model = model_override or self.model
        if model not in self.allowed:
            raise ValueError(f'Gemini model is not in the explicit allow-list: {model}')

        created = datetime.now(UTC)
        try:
            usage_id = self.repository.reserve_llm_request(
                request_date=request_date(self.settings),
                provider='gemini',
                model_id=model,
                purpose=purpose,
                daily_budget=self.settings.gemini_daily_request_budget,
                input_estimated_tokens=estimated_input_tokens,
                created_at=created.isoformat(),
            )
        except RuntimeError as exc:
            raise ProviderRequestError(
                str(exc),
                provider='gemini',
                model=model,
                provider_exhausted=True,
                retryable=False,
                api_call_made=False,
            ) from exc

        try:
            response = self.client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type='application/json',
                    response_json_schema=schema.model_json_schema(),
                    max_output_tokens=self.settings.gemini_max_output_tokens,
                    thinking_config=types.ThinkingConfig(
                        thinking_level=self.settings.gemini_thinking_level
                    ),
                ),
            )
            parsed = schema.model_validate_json(response.text)
            usage = getattr(response, 'usage_metadata', None)
            output_tokens = int(
                (getattr(usage, 'candidates_token_count', 0) or 0)
                + (getattr(usage, 'thoughts_token_count', 0) or 0)
            )
            metadata = {
                'input_tokens': getattr(usage, 'prompt_token_count', None),
                'output_tokens': output_tokens,
                'total_tokens': getattr(usage, 'total_token_count', None),
                'thinking_level': self.settings.gemini_thinking_level,
            }
            self.repository.complete_llm_request(
                usage_id,
                status='success',
                output_tokens=output_tokens,
                error=None,
                completed_at=datetime.now(UTC).isoformat(),
            )
            return parsed, model, metadata
        except Exception as exc:
            code = _status_code(exc)
            text = str(exc)
            folded = text.casefold()
            provider_exhausted = code in {401, 403} or (
                code == 429
                and any(
                    token in folded
                    for token in (
                        'project quota',
                        'billing',
                        'api key',
                    )
                )
                and 'per model' not in folded
            )
            retryable = code in {408, 429, 500, 502, 503, 504} or code is None
            self.repository.complete_llm_request(
                usage_id,
                status='error',
                output_tokens=None,
                error=f'{type(exc).__name__}: {exc}'[:2000],
                completed_at=datetime.now(UTC).isoformat(),
            )
            raise ProviderRequestError(
                f'Gemini {model} failed: {type(exc).__name__}: {exc}',
                provider='gemini',
                model=model,
                status_code=code,
                provider_exhausted=provider_exhausted,
                retryable=retryable,
                api_call_made=True,
            ) from exc
