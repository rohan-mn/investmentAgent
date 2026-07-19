from datetime import UTC, datetime

import pytest

from investment_risk_advisor.risk_engine.repository import Repository


def test_local_budget_blocks_before_extra_request(tmp_path):
    repo = Repository(tmp_path / 'budget.sqlite3')
    for _ in range(2):
        repo.reserve_llm_request(
            request_date='2026-07-19',
            provider='gemini',
            model_id='model',
            purpose='test',
            daily_budget=2,
            input_estimated_tokens=100,
            created_at=datetime.now(UTC).isoformat(),
        )
    with pytest.raises(RuntimeError, match='budget exhausted'):
        repo.reserve_llm_request(
            request_date='2026-07-19',
            provider='gemini',
            model_id='model',
            purpose='test',
            daily_budget=2,
            input_estimated_tokens=100,
            created_at=datetime.now(UTC).isoformat(),
        )
