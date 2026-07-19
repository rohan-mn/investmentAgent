from __future__ import annotations

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


class DebateService:
    """Compatibility wrapper over the Hermes anti-confirmation-bias profile."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.repository = Repository(settings.db_path)
        self.hermes = HermesKanbanCouncil(settings, self.repository)

    def assess_registry(
        self,
        advisor_report: dict | None = None,
        refresh: bool = False,
    ) -> tuple[dict, bool]:
        advisor_report = advisor_report or self.repository.latest_generated_report(
            'registry',
            'registry',
        )
        if not advisor_report:
            raise ValueError('No Hermes Advisor report exists')
        context = self.hermes.build_context()
        report, cached, _, _ = self.hermes.generate_debate(
            context,
            advisor_report,
            force=refresh,
        )
        return report, cached
