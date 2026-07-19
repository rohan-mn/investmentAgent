from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from investment_risk_advisor.advisor.schemas import RegistryAdvice
from investment_risk_advisor.debate.normalization import (
    normalize_debate_report,
)
from investment_risk_advisor.debate.schemas import DebateReport
from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.provider_config import (
    diagnose_selected_provider,
    sync_council_profiles,
)
from investment_risk_advisor.settings import Settings
from investment_risk_advisor.workflow import CouncilWorkflowService


def read(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def validate_advisor(args) -> None:
    value = RegistryAdvice.model_validate(read(args.path))
    print(value.model_dump_json(indent=2))


def validate_debate(args) -> None:
    debate, notes = normalize_debate_report(
        read(args.path),
        read(args.advisor_path),
    )
    print(
        json.dumps(
            {
                'normalization_notes': notes,
                'report': debate.model_dump(mode='json'),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


def diagnose(_: argparse.Namespace) -> None:
    settings = Settings.load()
    service = HermesKanbanCouncil(settings)
    profiles = service.validate_profiles()
    service.sync_provider_configuration()
    service.ensure_board()
    reports = service.repository.fund_reports()
    provider = diagnose_selected_provider(settings)
    payload = {
        'status': 'ready',
        'model_request_consumed': False,
        **profiles,
        'provider_diagnostic': provider,
        'latest_risk_run_id': service.repository.latest_run_id(),
        'risk_report_count': len(reports),
        'workspace_root': str(settings.hermes_workspace_root),
        'execution_mode': settings.hermes_execution_mode,
        'kanban_max_retries': settings.hermes_kanban_max_retries,
        'advisor_input_token_limit': (
            settings.effective_advisor_input_token_limit
        ),
        'debate_input_token_limit': (
            settings.effective_debate_input_token_limit
        ),
    }
    print(json.dumps(payload, indent=2))



def inspect_context(_: argparse.Namespace) -> None:
    settings = Settings.load()
    service = HermesKanbanCouncil(settings)
    context = service.build_context(service.repository.latest_run_id())
    print(
        json.dumps(
            {
                'status': 'ok',
                'model_request_consumed': False,
                'execution_mode': settings.hermes_execution_mode,
                'context_mode': context.get('mode', 'full'),
                'estimated_input_tokens': context.get('estimated_input_tokens'),
                'configured_limit': settings.effective_advisor_input_token_limit,
                'fund_count': len(context.get('fund_rows', [])),
                'detail_fund_count': len(context.get('fund_detail_rows', [])),
            },
            indent=2,
        )
    )


def configure_provider(_: argparse.Namespace) -> None:
    settings = Settings.load()
    payload = sync_council_profiles(settings)
    payload['model_request_consumed'] = False
    payload['diagnostic'] = diagnose_selected_provider(settings)
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def recover(_: argparse.Namespace) -> None:
    payload = asyncio.run(CouncilWorkflowService(Settings.load()).recover())
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(prog='council-hermes')
    commands = parser.add_subparsers(dest='command', required=True)

    advisor = commands.add_parser('validate-advisor')
    advisor.add_argument('path')
    advisor.set_defaults(handler=validate_advisor)

    debate = commands.add_parser('validate-debate')
    debate.add_argument('path')
    debate.add_argument('advisor_path')
    debate.set_defaults(handler=validate_debate)

    commands.add_parser('diagnose').set_defaults(handler=diagnose)
    commands.add_parser('inspect-context').set_defaults(handler=inspect_context)
    commands.add_parser('configure-provider').set_defaults(
        handler=configure_provider
    )
    commands.add_parser('recover').set_defaults(handler=recover)

    args = parser.parse_args()
    args.handler(args)


if __name__ == '__main__':
    main()
