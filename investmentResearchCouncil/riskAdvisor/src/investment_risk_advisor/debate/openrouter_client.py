from __future__ import annotations

import json
import os
import ssl
from datetime import UTC, datetime
from typing import Any

import certifi
import requests
from pydantic import BaseModel
from requests.adapters import HTTPAdapter

from investment_risk_advisor.llm_budget import request_date
from investment_risk_advisor.model_errors import ProviderRequestError
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


def _extract_json(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find('{')
        end = text.rfind('}')
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


def build_openrouter_session(settings: Settings) -> requests.Session:
    """Create a fresh no-retry session for each quota-counted attempt."""
    session = requests.Session()
    session.trust_env = settings.openrouter_trust_env
    session.verify = certifi.where()
    session.headers.update(
        {
            'Authorization': f'Bearer {settings.openrouter_api_key}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'Accept-Encoding': 'identity',
            'Connection': 'close',
            'HTTP-Referer': settings.openrouter_http_referer,
            'X-Title': settings.openrouter_app_title,
            'User-Agent': 'investmentAgent-resilient-model-router/2.2',
        }
    )
    adapter = HTTPAdapter(
        max_retries=0,
        pool_connections=1,
        pool_maxsize=1,
        pool_block=True,
    )
    session.mount('https://', adapter)
    return session


def _error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
        error = payload.get('error') if isinstance(payload, dict) else None
        if isinstance(error, dict):
            return str(error.get('message') or error)
        return str(error or payload)
    except Exception:
        return response.text[:1200] or response.reason


def _account_wide_openrouter_limit(
    response: requests.Response,
    message: str,
) -> bool:
    folded = message.casefold()
    remaining = response.headers.get('X-RateLimit-Remaining')
    return response.status_code in {401, 403} or (
        response.status_code == 429
        and (
            'free-models-per-day' in folded
            or 'daily request' in folded
            or 'account' in folded and 'rate limit' in folded
            or remaining == '0' and 'upstream' not in folded
        )
    )


class OpenRouterDebateClient:
    """One explicit OpenRouter model attempt. Cross-model fallback lives elsewhere."""

    def __init__(self, settings: Settings, repository: Repository) -> None:
        if not settings.use_openrouter:
            raise ValueError(
                'OpenRouter is disabled by the active provider switch. '
                'Set USE_OPENROUTER=true and the other provider switches=false.'
            )
        if not settings.openrouter_api_key:
            raise ValueError('OPENROUTER_API_KEY is required for OpenRouter calls')
        self.settings = settings
        self.repository = repository

    @property
    def endpoint(self) -> str:
        return f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions"

    @property
    def timeout(self) -> tuple[float, float]:
        return (
            self.settings.openrouter_connect_timeout_seconds,
            self.settings.openrouter_request_timeout_seconds,
        )

    @staticmethod
    def _validate_model(model: str) -> None:
        if model == 'openrouter/free':
            return
        if not model.endswith(':free'):
            raise ValueError(
                'OpenRouter fallback models must end in :free or be openrouter/free'
            )

    def diagnose(self) -> dict[str, Any]:
        """Test TLS/API reachability without making a generation request."""
        session = build_openrouter_session(self.settings)
        models_url = f"{self.settings.openrouter_base_url.rstrip('/')}/models"
        proxy_names = ('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY')
        detected = {
            name: bool(os.environ.get(name) or os.environ.get(name.lower()))
            for name in proxy_names
        }
        try:
            response = session.get(models_url, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
            return {
                'status': 'ok',
                'generation_request_consumed': False,
                'transport': 'requests/urllib3',
                'http_status': response.status_code,
                'models_visible': len(payload.get('data', [])),
                'trust_env': session.trust_env,
                'proxy_environment_detected': detected,
                'certifi_bundle': certifi.where(),
                'openssl': ssl.OPENSSL_VERSION,
                'endpoint': models_url,
            }
        except requests.RequestException as exc:
            raise RuntimeError(
                'OpenRouter TLS diagnostic failed before model generation. '
                f'{type(exc).__name__}: {exc}. No generation quota was used.'
            ) from exc
        finally:
            session.close()

    def generate(
        self,
        *,
        prompt: str,
        system_instruction: str,
        schema: type[BaseModel],
        estimated_input_tokens: int,
        model_override: str | None = None,
        purpose: str = 'debate_registry',
    ) -> tuple[BaseModel, str, dict]:
        model = model_override or self.settings.openrouter_debate_model
        self._validate_model(model)
        created = datetime.now(UTC)
        try:
            usage_id = self.repository.reserve_llm_request(
                request_date=request_date(self.settings),
                provider='openrouter',
                model_id=model,
                purpose=purpose,
                daily_budget=self.settings.openrouter_daily_request_budget,
                input_estimated_tokens=estimated_input_tokens,
                created_at=created.isoformat(),
            )
        except RuntimeError as exc:
            raise ProviderRequestError(
                str(exc),
                provider='openrouter',
                model=model,
                provider_exhausted=True,
                retryable=False,
                api_call_made=False,
            ) from exc

        session = build_openrouter_session(self.settings)
        try:
            response = session.post(
                self.endpoint,
                timeout=self.timeout,
                json={
                    'model': model,
                    'messages': [
                        {'role': 'system', 'content': system_instruction},
                        {'role': 'user', 'content': prompt},
                    ],
                    'max_tokens': self.settings.openrouter_max_output_tokens,
                    'temperature': 0.1,
                    'response_format': {
                        'type': 'json_schema',
                        'json_schema': {
                            'name': schema.__name__,
                            'strict': True,
                            'schema': schema.model_json_schema(),
                        },
                    },
                    'provider': {'allow_fallbacks': False},
                },
            )
            if response.status_code >= 400:
                message = _error_message(response)
                exhausted = _account_wide_openrouter_limit(response, message)
                self.repository.complete_llm_request(
                    usage_id,
                    status='error',
                    output_tokens=None,
                    error=f'HTTP {response.status_code}: {message}'[:2000],
                    completed_at=datetime.now(UTC).isoformat(),
                )
                raise ProviderRequestError(
                    f'OpenRouter {model} returned HTTP {response.status_code}: {message}',
                    provider='openrouter',
                    model=model,
                    status_code=response.status_code,
                    provider_exhausted=exhausted,
                    retryable=response.status_code in {408, 409, 429, 500, 502, 503, 504},
                    api_call_made=True,
                )

            payload = response.json()
            content = payload['choices'][0]['message']['content']
            parsed = schema.model_validate(_extract_json(content))
            usage = payload.get('usage') or {}
            output_tokens = int(usage.get('completion_tokens') or 0)
            self.repository.complete_llm_request(
                usage_id,
                status='success',
                output_tokens=output_tokens,
                error=None,
                completed_at=datetime.now(UTC).isoformat(),
            )
            return parsed, model, {
                'input_tokens': usage.get('prompt_tokens'),
                'output_tokens': output_tokens,
                'total_tokens': usage.get('total_tokens'),
                'provider_fallbacks': False,
                'transport': 'requests/urllib3',
            }
        except ProviderRequestError:
            raise
        except requests.exceptions.SSLError as exc:
            message = f'TLS transport failed before a readable response: {exc}'
            self.repository.complete_llm_request(
                usage_id,
                status='error',
                output_tokens=None,
                error=message[:2000],
                completed_at=datetime.now(UTC).isoformat(),
            )
            raise ProviderRequestError(
                message,
                provider='openrouter',
                model=model,
                provider_exhausted=False,
                retryable=True,
                api_call_made=True,
            ) from exc
        except requests.RequestException as exc:
            message = f'OpenRouter transport failed: {type(exc).__name__}: {exc}'
            self.repository.complete_llm_request(
                usage_id,
                status='error',
                output_tokens=None,
                error=message[:2000],
                completed_at=datetime.now(UTC).isoformat(),
            )
            raise ProviderRequestError(
                message,
                provider='openrouter',
                model=model,
                provider_exhausted=False,
                retryable=True,
                api_call_made=True,
            ) from exc
        except Exception as exc:
            message = f'{type(exc).__name__}: {exc}'
            self.repository.complete_llm_request(
                usage_id,
                status='error',
                output_tokens=None,
                error=message[:2000],
                completed_at=datetime.now(UTC).isoformat(),
            )
            raise ProviderRequestError(
                message,
                provider='openrouter',
                model=model,
                provider_exhausted=False,
                retryable=True,
                api_call_made=True,
            ) from exc
        finally:
            session.close()
