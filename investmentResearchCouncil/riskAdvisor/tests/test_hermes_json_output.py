from pathlib import Path
from types import SimpleNamespace

import pytest

from investment_risk_advisor.hermes_orchestration import (
    HermesKanbanCouncil,
    _model_json_object,
)
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


def settings_for(tmp_path: Path) -> Settings:
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'db.sqlite3',
        hermes_workspace_root=tmp_path / 'runs',
        _env_file=None,
    )
    settings.prepare()
    return settings


def test_extracts_json_from_thinking_and_markdown_fence():
    text = '''
<think>I should explain this first.</think>
Here is the result:
```json
{"decision_summary":"summary","recommendations":[]}
```
'''
    result = _model_json_object(
        text,
        required_keys={'decision_summary', 'recommendations'},
    )
    assert result['decision_summary'] == 'summary'


def test_selects_schema_object_over_cli_diagnostics():
    text = '''
{"session_id":"s_123","usage":{"tokens":10}}
{"response":"{\\"overall_verdict\\":\\"mixed\\",\\"recommendation_challenges\\":[]}"}
'''
    result = _model_json_object(
        text,
        required_keys={'overall_verdict', 'recommendation_challenges'},
    )
    assert result['overall_verdict'] == 'mixed'


def test_query_uses_pure_scripted_z_mode(tmp_path: Path, monkeypatch):
    settings = settings_for(tmp_path)
    council = HermesKanbanCouncil(settings, Repository(settings.db_path))
    captured = {}

    def fake_run(command, **kwargs):
        captured['command'] = command
        return SimpleNamespace(
            returncode=0,
            stdout=b'{"decision_summary":"ok","recommendations":[]}',
            stderr=b'',
        )

    monkeypatch.setattr('investment_risk_advisor.hermes_orchestration.subprocess.run', fake_run)
    output = council._run_profile_query(
        profile='investment-advisor',
        skill='investment-advisor',
        prompt='return json',
        workspace=tmp_path,
    )
    assert captured['command'][:4] == [
        settings.hermes_executable,
        '-p',
        'investment-advisor',
        '-z',
    ]
    assert 'chat' not in captured['command']
    assert output.startswith('{')


def test_nonmatching_response_reports_discovered_keys():
    with pytest.raises(ValueError) as exc:
        _model_json_object(
            '{"message":"plain answer"}',
            required_keys={'decision_summary', 'recommendations'},
        )
    assert 'Required keys' in str(exc.value)
