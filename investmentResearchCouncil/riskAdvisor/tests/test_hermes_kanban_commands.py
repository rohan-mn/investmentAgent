from __future__ import annotations

import subprocess
from pathlib import Path

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


def test_created_worker_task_pins_role_skill(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    settings = Settings(
        project_root=project_root,
        db_path=tmp_path / 'test.sqlite3',
        hermes_workspace_root=tmp_path / 'workspaces',
        _env_file=None,
    )
    settings.prepare()
    commands: list[list[str]] = []

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout='{"id":"t_test"}',
            stderr='',
        )

    council = HermesKanbanCouncil(
        settings,
        Repository(settings.db_path),
        runner=runner,
    )
    task_id = council._create_task(
        title='Advice',
        body='Read the evidence.',
        assignee='investment-advisor',
        workspace=tmp_path,
        idempotency_key='advice-hash',
        skill='investment-advisor',
    )

    assert task_id == 't_test'
    command = commands[0]
    assert command[:4] == ['hermes', 'kanban', '--board', 'investment-council']
    assert '--assignee' in command
    assert command[command.index('--assignee') + 1] == 'investment-advisor'
    assert command[command.index('--skill') + 1] == 'investment-advisor'
    assert command[command.index('--workspace') + 1].startswith('dir:')
    assert command[command.index('--max-retries') + 1] == '1'
