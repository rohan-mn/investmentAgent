from datetime import UTC, datetime
from pathlib import Path

from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.risk_engine.schemas import RiskRunSummary


def test_repository_stores_summary(tmp_path: Path):
    repo = Repository(tmp_path / "db.sqlite3")
    repo.start_run("run", datetime.now(UTC).isoformat())
    summary = RiskRunSummary(
        run_id="run",
        started_at=datetime.now(UTC),
        finished_at=datetime.now(UTC),
        requested_fund_ids=None,
        funds_discovered=1,
        reports_created=1,
        reports_failed=0,
        comparison_created=True,
    )
    repo.finish_run(summary)
    assert repo.latest_summary()["run_id"] == "run"
