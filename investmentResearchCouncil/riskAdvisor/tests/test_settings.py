from pathlib import Path

from investment_risk_advisor.settings import Settings


def test_gemini_model_csv_from_dotenv(tmp_path: Path) -> None:
    env_file = tmp_path / '.env'
    env_file.write_text(
        'GEMINI_FREE_MODELS=gemini-3.1-flash-lite\n',
        encoding='utf-8',
    )
    settings = Settings(project_root=tmp_path, _env_file=env_file)
    assert settings.gemini_free_models == ['gemini-3.1-flash-lite']


def test_gemini_model_json_array_from_dotenv(tmp_path: Path) -> None:
    env_file = tmp_path / '.env'
    env_file.write_text(
        'GEMINI_FREE_MODELS=["gemini-3.1-flash-lite"]\n',
        encoding='utf-8',
    )
    settings = Settings(project_root=tmp_path, _env_file=env_file)
    assert settings.gemini_free_models == ['gemini-3.1-flash-lite']


def test_multiple_gemini_models_and_routes_are_accepted(tmp_path: Path) -> None:
    env_file = tmp_path / '.env'
    env_file.write_text(
        'GEMINI_FREE_MODELS=gemini-3.1-flash-lite,gemini-3.5-flash\n'
        'DEBATE_MODEL_CHAIN=openrouter:google/gemma-4-31b-it:free,'
        'gemini:gemini-3.1-flash-lite,openrouter:openrouter/free\n',
        encoding='utf-8',
    )
    settings = Settings(project_root=tmp_path, _env_file=env_file)
    assert settings.gemini_free_models == [
        'gemini-3.1-flash-lite',
        'gemini-3.5-flash',
    ]
    assert settings.debate_model_chain[-1] == 'openrouter:openrouter/free'
