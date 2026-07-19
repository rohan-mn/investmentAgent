from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


def now_utc() -> datetime:
    return datetime.now(UTC)


def request_date(settings: Settings) -> str:
    return now_utc().astimezone(ZoneInfo(settings.budget_timezone)).date().isoformat()


def budgets(settings: Settings) -> dict[str, int]:
    return {
        'advisor_agent': settings.effective_hermes_advisor_daily_budget,
        'bias_review_agent': settings.effective_hermes_debate_daily_budget,
    }


def budget_status(settings: Settings, repository: Repository) -> dict:
    return {
        'date': request_date(settings),
        'timezone': settings.budget_timezone,
        'providers': repository.budget_usage(request_date(settings), budgets(settings)),
        'policy': 'Each Hermes Kanban worker run counts once locally. Exactly one inference backend is enabled, cross-provider fallbacks are disabled, and cache hits consume zero worker runs.',
    }
