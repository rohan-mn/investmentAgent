from pathlib import Path

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


def test_query_mode_is_default_and_uses_single_turn_profile(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'db.sqlite3',
        hermes_workspace_root=tmp_path / 'runs',
        _env_file=None,
    )
    settings.prepare()
    assert settings.hermes_execution_mode == 'query'


def test_query_prompt_requires_json_only(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'db.sqlite3',
        hermes_workspace_root=tmp_path / 'runs',
        _env_file=None,
    )
    settings.prepare()
    council = HermesKanbanCouncil(settings, Repository(settings.db_path))
    prompt = council._query_prompt({'output_schema': {'type': 'object'}}, 'out.json')
    assert 'Return exactly one JSON object' in prompt
    assert 'Do not call tools' in prompt
