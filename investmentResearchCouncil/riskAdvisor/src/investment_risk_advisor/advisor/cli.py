from __future__ import annotations

import argparse
import json

from investment_risk_advisor.settings import Settings
from investment_risk_advisor.risk_engine.repository import Repository

from .service import AdvisorService


def dump(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def assess(args) -> None:
    service = AdvisorService(Settings.load())
    payload, cached = service.assess_fund(args.fund, refresh=args.refresh)
    dump({"cached": cached, "report": payload})


def council(args) -> None:
    service = AdvisorService(Settings.load())
    payload, cached = service.assess_registry(refresh=args.refresh)
    dump({"cached": cached, "report": payload})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="council-advisor")
    commands = parser.add_subparsers(dest="command", required=True)

    fund = commands.add_parser("assess")
    fund.add_argument("--fund", required=True)
    fund.add_argument("--refresh", action="store_true")
    fund.set_defaults(handler=assess)

    registry = commands.add_parser("council")
    registry.add_argument("--refresh", action="store_true")
    registry.set_defaults(handler=council)

    latest = commands.add_parser("latest")
    latest.add_argument("--limit", type=int, default=20)
    latest.set_defaults(
        handler=lambda args: dump(
            Repository(Settings.load().db_path).latest_advisor_reports(args.limit)
        )
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
