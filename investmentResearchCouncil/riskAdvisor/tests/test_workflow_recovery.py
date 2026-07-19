from __future__ import annotations

import json
import sys
import types as module_types
from datetime import UTC, datetime
from pathlib import Path

# The build sandbox does not install google-genai. The workflow recovery tests
# do not call Gemini, so a minimal import stub is sufficient.
if 'google.genai' not in sys.modules:
    google_module = module_types.ModuleType('google')
    genai_module = module_types.ModuleType('google.genai')
    genai_types_module = module_types.ModuleType('google.genai.types')
    genai_module.types = genai_types_module
    google_module.genai = genai_module
    sys.modules.setdefault('google', google_module)
    sys.modules['google.genai'] = genai_module
    sys.modules['google.genai.types'] = genai_types_module

from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings
from investment_risk_advisor.workflow import CouncilWorkflowService


def make_settings(tmp_path: Path) -> Settings:
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'recovery.sqlite3',
        _env_file=None,
    )
    settings.prepare()
    return settings


def test_workflow_recovery_methods_are_class_members(tmp_path: Path) -> None:
    service = CouncilWorkflowService(make_settings(tmp_path))

    assert callable(service.latest)
    assert callable(service.retry_advisor)
    assert callable(service.retry_debate)


def test_latest_hydrates_last_successful_reports_without_api_calls(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)
    repository = Repository(settings.db_path)
    now = datetime.now(UTC).isoformat()

    repository.save_advisor(
        'registry',
        'registry',
        'advisor-hash',
        'gemini-test',
        json.dumps({'summary': 'stored advisor'}),
        now,
    )
    repository.save_advisor(
        'debate_registry',
        'registry',
        'debate-hash',
        'openrouter-test',
        json.dumps({'verdict': 'stored debate'}),
        now,
    )
    repository.save_council_run(
        'workflow',
        'risk-run',
        {
            'workflow_run_id': 'workflow',
            'risk_run_id': 'risk-run',
            'steps': {
                'risk': {'status': 'success'},
                'advisor': {'status': 'error'},
                'debate': {'status': 'skipped'},
            },
            'errors': ['Advisor: provider failed'],
            'risk_rows': [],
            'status': 'partial',
        },
        now,
    )

    payload = CouncilWorkflowService(settings).latest()

    assert payload is not None
    assert payload['advisor']['summary'] == 'stored advisor'
    assert payload['debate']['verdict'] == 'stored debate'
    assert payload['steps']['advisor']['status'] == 'fallback'
    assert payload['steps']['debate']['status'] == 'fallback'
