from __future__ import annotations

import argparse
import asyncio
import json

from investment_risk_advisor.settings import Settings

from .repository import Repository
from .service import RiskEngineService


def dump(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


async def run_engine(args) -> None:
    settings = Settings.load()
    service = RiskEngineService(settings)
    fund_ids = (
        [item.strip() for item in args.funds.split(",") if item.strip()]
        if args.funds
        else None
    )
    summary = await service.run(fund_ids)
    dump(summary.model_dump(mode="json"))


def validate_config() -> None:
    settings = Settings.load()
    required = [
        settings.risk_policy_path,
        settings.benchmark_proxies_path,
        settings.advisor_models_path,
        settings.principles_path,
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise SystemExit(f"Missing configuration files: {missing}")
    dump(
        {
            "status": "ok",
            "backend": settings.backend_base_url,
            "database": str(settings.db_path),
            "analysis_currency": settings.analysis_currency,
            "gemini_models": settings.gemini_free_models,
        }
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="council-risk")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run")
    run.add_argument(
        "--funds",
        help="Optional comma-separated fund IDs; default is every registry fund.",
    )
    run.set_defaults(handler=lambda args: asyncio.run(run_engine(args)))

    commands.add_parser("validate-config").set_defaults(
        handler=lambda _: validate_config()
    )

    latest = commands.add_parser("latest")
    latest.set_defaults(
        handler=lambda _: dump(Repository(Settings.load().db_path).latest_summary())
    )

    fund = commands.add_parser("fund")
    fund.add_argument("fund_id")
    fund.set_defaults(
        handler=lambda args: dump(
            Repository(Settings.load().db_path).fund_report(args.fund_id)
        )
    )

    comparisons = commands.add_parser("comparisons")
    comparisons.set_defaults(
        handler=lambda _: dump(Repository(Settings.load().db_path).comparison())
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
