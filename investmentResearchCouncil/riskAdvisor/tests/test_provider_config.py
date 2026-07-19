from pathlib import Path

import yaml

from investment_risk_advisor.provider_config import (
    normalize_ollama_openai_base_url,
    sync_profile_provider,
)
from investment_risk_advisor.settings import Settings


def test_ollama_url_gets_v1_suffix() -> None:
    assert normalize_ollama_openai_base_url(
        'http://127.0.0.1:11434'
    ) == 'http://127.0.0.1:11434/v1'


def test_local_mode_removes_cloud_keys_and_fallbacks(
    tmp_path: Path,
    monkeypatch,
) -> None:
    hermes_home = tmp_path / 'hermes'
    profile = hermes_home / 'profiles' / 'investment-advisor'
    profile.mkdir(parents=True)
    (profile / '.env').write_text(
        'GEMINI_API_KEY=old\nOPENROUTER_API_KEY=old\nOTHER=value\n',
        encoding='utf-8',
    )
    monkeypatch.setenv('HERMES_HOME', str(hermes_home))

    settings = Settings(
        project_root=tmp_path,
        use_local_model=True,
        use_gemini=False,
        use_openrouter=False,
        ollama_model='llama3.2:1b',
        _env_file=None,
    )
    sync_profile_provider(settings, 'investment-advisor')

    config = yaml.safe_load((profile / 'config.yaml').read_text())
    assert config['model']['provider'] == 'custom'
    assert config['model']['default'] == 'llama3.2:1b'
    assert config['model']['base_url'].endswith('/v1')
    assert config['fallback_providers'] == []
    env = (profile / '.env').read_text()
    assert 'GEMINI_API_KEY' not in env
    assert 'OPENROUTER_API_KEY' not in env
    assert 'OTHER=value' in env


def test_gemini_mode_copies_only_gemini_key(
    tmp_path: Path,
    monkeypatch,
) -> None:
    hermes_home = tmp_path / 'hermes'
    profile = hermes_home / 'profiles' / 'investment-advisor'
    profile.mkdir(parents=True)
    monkeypatch.setenv('HERMES_HOME', str(hermes_home))
    (tmp_path / '.env').write_text(
        'GEMINI_API_KEY=gem-key\nOPENROUTER_API_KEY=or-key\n',
        encoding='utf-8',
    )

    settings = Settings(
        project_root=tmp_path,
        use_local_model=False,
        use_gemini=True,
        use_openrouter=False,
        gemini_api_key='gem-key',
        _env_file=None,
    )
    sync_profile_provider(settings, 'investment-advisor')

    config = yaml.safe_load((profile / 'config.yaml').read_text())
    assert config['model']['provider'] == 'gemini'
    assert config['fallback_providers'] == []
    env = (profile / '.env').read_text()
    assert 'GEMINI_API_KEY=gem-key' in env
    assert 'OPENROUTER_API_KEY' not in env
