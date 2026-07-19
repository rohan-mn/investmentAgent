from __future__ import annotations

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


class AdvisorService:
    """Compatibility wrapper over the Hermes investment-advisor profile."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.repository = Repository(settings.db_path)
        self.hermes = HermesKanbanCouncil(settings, self.repository)

    def assess_registry(self, refresh: bool = False) -> tuple[dict, bool]:
        context = self.hermes.build_context()
        report, cached, _, _ = self.hermes.generate_advisor(
            context,
            force=refresh,
        )
        return report, cached

    def assess_fund(self, fund_id: str, refresh: bool = False) -> tuple[dict, bool]:
        raise ValueError(
            'Hermes Council v3 produces decision-oriented registry advice. '
            'Use council-advisor council or the Council UI; individual-fund '
            'advice will be added after the registry recommendation contract is stable.'
        )
