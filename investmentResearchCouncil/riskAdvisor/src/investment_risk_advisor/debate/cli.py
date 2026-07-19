from __future__ import annotations

import argparse
import json

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings

from .service import DebateService


def dump(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(prog='council-debate')
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument(
        '--diagnose',
        action='store_true',
        help='Verify Hermes profiles and Kanban board without a model call.',
    )
    parser.add_argument(
        '--latest',
        action='store_true',
        help='Print the latest stored bias-review report without a model call.',
    )
    args = parser.parse_args()
    settings = Settings.load()
    repository = Repository(settings.db_path)

    if args.diagnose:
        service = HermesKanbanCouncil(settings, repository)
        payload = service.validate_profiles()
        service.ensure_board()
        dump({'status': 'ok', 'model_request_consumed': False, **payload})
        return

    if args.latest:
        dump(repository.latest_generated_report('debate_registry', 'registry'))
        return

    report, cached = DebateService(settings).assess_registry(refresh=args.refresh)
    dump({'cached': cached, 'report': report})


if __name__ == '__main__':
    main()
