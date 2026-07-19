from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
import yaml

from investment_risk_advisor.settings import Settings

_CLOUD_KEY_NAMES = {
    'GEMINI_API_KEY',
    'GOOGLE_API_KEY',
    'OPENROUTER_API_KEY',
}


def hermes_base() -> Path:
    explicit = os.environ.get('HERMES_HOME')
    if explicit:
        return Path(explicit).expanduser().resolve()
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            raise RuntimeError('LOCALAPPDATA is not set')
        return Path(local) / 'hermes'
    return Path.home() / '.hermes'


def profile_root(name: str) -> Path:
    return hermes_base() / 'profiles' / name


def normalize_ollama_openai_base_url(value: str) -> str:
    raw = value.strip().rstrip('/')
    if not raw:
        raise ValueError('OLLAMA_BASE_URL cannot be empty')
    parsed = urlsplit(raw)
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc:
        raise ValueError(
            'OLLAMA_BASE_URL must be an HTTP URL such as '
            'http://127.0.0.1:11434/v1'
        )
    path = parsed.path.rstrip('/')
    if not path.endswith('/v1'):
        path = f'{path}/v1' if path else '/v1'
    return urlunsplit((parsed.scheme, parsed.netloc, path, '', ''))


def selected_model_config(settings: Settings) -> dict[str, Any]:
    if settings.use_local_model:
        return {
            'provider': 'custom',
            'default': settings.ollama_model,
            'base_url': normalize_ollama_openai_base_url(
                settings.ollama_base_url
            ),
            'api_mode': 'chat_completions',
            'context_length': settings.ollama_context_length,
        }
    if settings.use_gemini:
        return {
            'provider': 'gemini',
            'default': settings.gemini_model,
            'api_mode': 'chat_completions',
        }
    return {
        'provider': 'openrouter',
        'default': settings.openrouter_model,
        'api_mode': 'chat_completions',
    }


def _read_project_env(settings: Settings) -> dict[str, str]:
    path = settings.project_root / '.env'
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        values[key.strip()] = value.strip()
    return values


def _sync_profile_env(settings: Settings, target: Path) -> None:
    existing: list[str] = []
    if target.exists():
        existing = target.read_text(encoding='utf-8').splitlines()
    retained = [
        line
        for line in existing
        if not any(line.startswith(f'{key}=') for key in _CLOUD_KEY_NAMES)
    ]

    project_values = _read_project_env(settings)
    if settings.use_gemini:
        value = (
            project_values.get('GEMINI_API_KEY')
            or project_values.get('GOOGLE_API_KEY')
            or settings.gemini_api_key
        )
        if not value:
            raise ValueError('GEMINI_API_KEY is missing')
        retained.append(f'GEMINI_API_KEY={value}')
    elif settings.use_openrouter:
        value = (
            project_values.get('OPENROUTER_API_KEY')
            or settings.openrouter_api_key
        )
        if not value:
            raise ValueError('OPENROUTER_API_KEY is missing')
        retained.append(f'OPENROUTER_API_KEY={value}')

    target.write_text(
        '\n'.join(retained).rstrip() + ('\n' if retained else ''),
        encoding='utf-8',
    )


def sync_profile_provider(
    settings: Settings,
    profile_name: str,
    *,
    project: Path | None = None,
) -> dict[str, Any]:
    root = profile_root(profile_name)
    if not root.exists():
        raise RuntimeError(f'Hermes profile does not exist: {profile_name}')

    config_path = root / 'config.yaml'
    config: dict[str, Any] = {}
    if config_path.exists():
        config = yaml.safe_load(config_path.read_text(encoding='utf-8')) or {}

    config['model'] = selected_model_config(settings)
    # Strict provider mode: no cross-provider or same-provider fallbacks.
    config['fallback_providers'] = []
    config.pop('fallback_model', None)

    terminal = config.setdefault('terminal', {})
    terminal['backend'] = 'local'
    terminal['cwd'] = (project or settings.project_root).as_posix()

    if settings.hermes_execution_mode == 'query':
        config['toolsets'] = []
        config.setdefault('agent', {})['max_turns'] = 1
    else:
        config['toolsets'] = ['terminal', 'skills']
        config.setdefault('agent', {})['max_turns'] = (
            3 if settings.use_local_model else 4
        )
    kanban = config.setdefault('kanban', {})
    kanban['dispatch_in_gateway'] = True
    kanban['dispatch_interval_seconds'] = 10
    kanban['auto_decompose'] = False

    auxiliary = config.setdefault('auxiliary', {})
    for task_name in (
        'compression',
        'title_generation',
        'approval',
        'skills_hub',
        'mcp',
        'web_extract',
        'kanban_decomposer',
        'profile_describer',
    ):
        task = auxiliary.setdefault(task_name, {})
        task['provider'] = 'main'
        task['model'] = ''

    config_path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True),
        encoding='utf-8',
    )
    _sync_profile_env(settings, root / '.env')
    return config['model']


def sync_council_profiles(settings: Settings) -> dict[str, Any]:
    profiles = (
        settings.hermes_advisor_profile,
        settings.hermes_debate_profile,
    )
    models = {
        profile: sync_profile_provider(settings, profile)
        for profile in profiles
    }
    return {
        'active_backend': settings.active_model_backend,
        'active_model': settings.active_model_name,
        'fallbacks_enabled': False,
        'profiles': models,
    }


def diagnose_selected_provider(settings: Settings) -> dict[str, Any]:
    base = {
        'active_backend': settings.active_model_backend,
        'active_model': settings.active_model_name,
        'fallbacks_enabled': False,
        'model_request_consumed': False,
    }
    if not settings.use_local_model:
        return {
            **base,
            'status': 'configured',
            'credential_present': bool(
                settings.gemini_api_key
                if settings.use_gemini
                else settings.openrouter_api_key
            ),
        }

    models_url = (
        normalize_ollama_openai_base_url(settings.ollama_base_url).rstrip('/')
        + '/models'
    )
    try:
        response = httpx.get(models_url, timeout=5.0, trust_env=False)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise RuntimeError(
            'Ollama is not reachable. Start Ollama and verify '
            f'{models_url}. {type(exc).__name__}: {exc}'
        ) from exc

    model_ids = [
        str(item.get('id'))
        for item in payload.get('data', [])
        if isinstance(item, dict) and item.get('id')
    ]
    if settings.ollama_model not in model_ids:
        raise RuntimeError(
            f'Ollama model {settings.ollama_model!r} is not installed. '
            f'Visible models: {model_ids}. Run: ollama pull '
            f'{settings.ollama_model}'
        )
    return {
        **base,
        'status': 'ready',
        'endpoint': models_url,
        'models_visible': model_ids,
        'context_length_configured': settings.ollama_context_length,
    }
