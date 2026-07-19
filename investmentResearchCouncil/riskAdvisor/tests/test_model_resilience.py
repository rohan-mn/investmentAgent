from pathlib import Path

import pytest
from pydantic import ValidationError

from investment_risk_advisor.settings import Settings


def test_default_backend_is_local(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        _env_file=None,
    )
    assert settings.active_model_backend == 'ollama'
    assert settings.active_model_name == 'llama3.2:1b'


def test_exactly_one_backend_must_be_enabled(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match='Exactly one'):
        Settings(
            project_root=tmp_path,
            use_local_model=True,
            use_gemini=True,
            gemini_api_key='test',
            _env_file=None,
        )


def test_gemini_only_mode(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        use_local_model=False,
        use_gemini=True,
        use_openrouter=False,
        gemini_api_key='test',
        _env_file=None,
    )
    assert settings.active_model_backend == 'gemini'
    assert settings.active_model_name == 'gemini-3.1-flash-lite'


def test_openrouter_only_mode(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        use_local_model=False,
        use_gemini=False,
        use_openrouter=True,
        openrouter_api_key='test',
        _env_file=None,
    )
    assert settings.active_model_backend == 'openrouter'
    assert settings.active_model_name == 'openrouter/free'
