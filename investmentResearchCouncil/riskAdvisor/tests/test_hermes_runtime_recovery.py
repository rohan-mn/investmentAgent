from __future__ import annotations

import json
import subprocess
from pathlib import Path

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings
from investment_risk_advisor.workflow import CouncilWorkflowService


def make_settings(tmp_path: Path) -> Settings:
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'runtime.sqlite3',
        hermes_workspace_root=tmp_path / 'hermes_runs',
        _env_file=None,
    )
    settings.prepare()
    settings.db_path = (tmp_path / 'runtime.sqlite3').resolve()
    settings.hermes_workspace_root = (tmp_path / 'hermes_runs').resolve()
    settings.hermes_workspace_root.mkdir(parents=True, exist_ok=True)
    return settings


def valid_advice() -> dict:
    def recommendation(recommendation_id: str, fund_id: str) -> dict:
        return {
            'recommendation_id': recommendation_id,
            'fund_ids': [fund_id],
            'decision': 'consider',
            'portfolio_role': 'broad equity core',
            'conviction': 'medium',
            'advice': f'Consider {fund_id} after checking costs.',
            'why_this_choice': [
                'It is more diversified than a sector fund.',
                'Its historical drawdown is lower than concentrated alternatives.',
            ],
            'evidence': [
                {
                    'fund_id': fund_id,
                    'metric': 'risk_score',
                    'value': '35.0',
                    'interpretation': 'Moderate relative risk.',
                },
                {
                    'fund_id': fund_id,
                    'metric': 'max_drawdown',
                    'value': '-25%',
                    'interpretation': 'A material temporary loss remains possible.',
                },
            ],
            'tradeoffs': ['Costs and taxation require review.'],
            'alternatives_considered': [
                {
                    'fund_id': 'qqq',
                    'why_not_preferred': 'More concentrated exposure.',
                }
            ],
            'simple_scenario': {
                'investor_situation': 'A hypothetical investor has emergency cash.',
                'goal': 'Long-term diversified equity exposure.',
                'time_horizon': '10 years',
                'example_amount': '₹10,000',
                'how_the_advice_applies': 'Use one broad vehicle rather than duplicates.',
                'what_could_go_wrong': 'A bear market may cause a large temporary loss.',
            },
            'conditions_that_would_change_advice': [
                'A materially higher total cost than alternatives.'
            ],
        }

    return {
        'decision_summary': 'Prefer broad exposure after cost checks.',
        'recommendations': [
            recommendation('us-core', 'voo'),
            recommendation('india-core', 'uti-nifty-50-index'),
        ],
        'defer_or_avoid': [],
        'redundancy_actions': [],
        'important_missing_facts': ['Costs and taxation.'],
        'principles_applied': ['broad_market_default'],
        'limitations': ['No personal portfolio supplied.'],
        'not_personalized': True,
    }


def test_runtime_decodes_hermes_utf8_bytes_on_windows(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)

    def runner(command: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                'investment-advisor\nanti-confirmation-bias\n'
                'Hermes ✓ UTF-8\n'
            ).encode('utf-8'),
            stderr=b'',
        )

    service = HermesKanbanCouncil(
        settings,
        Repository(settings.db_path),
        runner=runner,
    )

    payload = service.validate_profiles()

    assert payload['advisor_profile'] == 'investment-advisor'
    assert payload['debate_profile'] == 'anti-confirmation-bias'


def test_completed_advisor_workspace_is_recovered_without_runner(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)
    context = {
        'estimated_input_tokens': 100,
        'fund_rows': [['voo']],
        'decision_requirements': ['give advice'],
    }
    workspace = settings.hermes_workspace_root / 'advisor-existing'
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / 'advisor_input.json').write_text(
        json.dumps({'context': context}),
        encoding='utf-8',
    )
    (workspace / 'advisor_output.json').write_text(
        json.dumps(valid_advice()),
        encoding='utf-8',
    )

    def forbidden_runner(_: list[str]):
        raise AssertionError('Hermes CLI must not run during workspace recovery')

    service = HermesKanbanCouncil(
        settings,
        Repository(settings.db_path),
        runner=forbidden_runner,
    )

    recovered, recovered_workspace = service.recover_advisor_output(context)

    assert recovered is not None
    assert recovered_workspace == workspace
    assert recovered['recommendations'][0]['recommendation_id'] == 'us-core'


def test_retry_resolves_latest_valid_risk_run(tmp_path: Path) -> None:
    service = CouncilWorkflowService(make_settings(tmp_path))
    service.repository.fund_reports = lambda run_id=None: (
        [{'fund_id': 'voo'}] if run_id == 'latest-valid' else []
    )
    service.repository.latest_run_id = lambda: 'latest-valid'

    assert service._resolve_risk_run_id({'risk_run_id': 'stale-run'}) == 'latest-valid'
