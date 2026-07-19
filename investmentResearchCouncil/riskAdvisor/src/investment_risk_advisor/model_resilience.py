from __future__ import annotations

from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from investment_risk_advisor.advisor.gemini_client import GeminiFreeTierClient
from investment_risk_advisor.debate.openrouter_client import OpenRouterDebateClient
from investment_risk_advisor.model_errors import ProviderRequestError
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


T = TypeVar('T', bound=BaseModel)


@dataclass(frozen=True)
class ModelRoute:
    provider: str
    model: str

    @classmethod
    def parse(cls, value: str) -> 'ModelRoute':
        provider, separator, model = value.partition(':')
        provider = provider.strip().lower()
        model = model.strip()
        if not separator or provider not in {'gemini', 'openrouter'} or not model:
            raise ValueError(
                'Model route must use provider:model, where provider is '
                f'gemini or openrouter. Invalid route: {value!r}'
            )
        return cls(provider=provider, model=model)

    @property
    def label(self) -> str:
        return f'{self.provider}:{self.model}'


class ModelFallbackExhausted(RuntimeError):
    def __init__(self, purpose: str, attempts: list[dict], max_attempts: int) -> None:
        self.purpose = purpose
        self.attempts = attempts
        self.max_attempts = max_attempts
        detail = ' | '.join(
            f"{item['route']} -> {item['category']}: {item['error']}"
            for item in attempts[-6:]
        )
        super().__init__(
            f'All bounded model routes failed for {purpose}. '
            f'Generation attempts: {sum(1 for item in attempts if item.get("api_call_made"))}/'
            f'{max_attempts}. {detail}'
        )


class ResilientStructuredClient:
    """Bounded cross-provider fallback with no same-model retries."""

    def __init__(self, settings: Settings, repository: Repository) -> None:
        self.settings = settings
        self.repository = repository

    @staticmethod
    def _classify(exc: Exception, route: ModelRoute) -> dict:
        if isinstance(exc, ProviderRequestError):
            category = (
                'provider_exhausted'
                if exc.provider_exhausted
                else 'model_or_transport_failure'
            )
            return {
                'category': category,
                'provider_exhausted': exc.provider_exhausted,
                'retryable': exc.retryable,
                'api_call_made': exc.api_call_made,
                'status_code': exc.status_code,
                'error': str(exc),
            }

        text = str(exc).casefold()
        local_budget = 'local ' in text and 'daily request budget exhausted' in text
        auth_failure = any(token in text for token in ('401', '403', 'invalid api key'))
        return {
            'category': 'provider_exhausted' if local_budget or auth_failure else 'unexpected_error',
            'provider_exhausted': local_budget or auth_failure,
            'retryable': not (local_budget or auth_failure),
            'api_call_made': not local_budget,
            'status_code': None,
            'error': f'{type(exc).__name__}: {exc}',
        }

    def generate(
        self,
        *,
        prompt: str,
        system_instruction: str,
        schema: type[T],
        purpose: str,
        estimated_input_tokens: int,
        chain: list[str],
    ) -> tuple[T, str, str, dict]:
        routes: list[ModelRoute] = []
        seen: set[str] = set()
        for item in chain:
            route = ModelRoute.parse(item)
            if route.label not in seen:
                seen.add(route.label)
                routes.append(route)

        if not routes:
            raise ValueError(f'No model routes configured for {purpose}')

        max_attempts = self.settings.llm_max_attempts_per_stage
        blocked_providers: set[str] = set()
        attempts: list[dict] = []
        api_attempts = 0

        for route in routes:
            if route.provider in blocked_providers:
                attempts.append(
                    {
                        'route': route.label,
                        'provider': route.provider,
                        'model': route.model,
                        'category': 'skipped_provider_exhausted',
                        'provider_exhausted': True,
                        'retryable': False,
                        'api_call_made': False,
                        'status_code': None,
                        'error': 'An earlier attempt showed this provider is exhausted or unavailable.',
                    }
                )
                continue

            if api_attempts >= max_attempts:
                break

            try:
                if route.provider == 'gemini':
                    parsed, model_id, usage = GeminiFreeTierClient(
                        self.settings,
                        self.repository,
                    ).generate(
                        prompt=prompt,
                        system_instruction=system_instruction,
                        schema=schema,
                        purpose=purpose,
                        estimated_input_tokens=estimated_input_tokens,
                        model_override=route.model,
                    )
                else:
                    parsed, model_id, usage = OpenRouterDebateClient(
                        self.settings,
                        self.repository,
                    ).generate(
                        prompt=prompt,
                        system_instruction=system_instruction,
                        schema=schema,
                        estimated_input_tokens=estimated_input_tokens,
                        model_override=route.model,
                        purpose=purpose,
                    )

                api_attempts += 1
                success_attempt = {
                    'route': route.label,
                    'provider': route.provider,
                    'model': model_id,
                    'category': 'success',
                    'provider_exhausted': False,
                    'retryable': False,
                    'api_call_made': True,
                    'status_code': 200,
                }
                attempts.append(success_attempt)
                metadata = {
                    **usage,
                    'route': route.label,
                    'fallback_used': api_attempts > 1 or any(
                        item['category'].startswith('skipped_')
                        for item in attempts[:-1]
                    ),
                    'attempt_count': api_attempts,
                    'max_attempts': max_attempts,
                    'attempts': attempts,
                }
                return parsed, route.provider, model_id, metadata
            except Exception as exc:
                classified = self._classify(exc, route)
                if classified['api_call_made']:
                    api_attempts += 1
                attempts.append(
                    {
                        'route': route.label,
                        'provider': route.provider,
                        'model': route.model,
                        **classified,
                    }
                )
                if classified['provider_exhausted']:
                    blocked_providers.add(route.provider)
                if not classified['retryable'] and not classified['provider_exhausted']:
                    continue

        raise ModelFallbackExhausted(purpose, attempts, max_attempts)
