from pathlib import Path

from investment_risk_advisor.debate.openrouter_client import build_openrouter_session
from investment_risk_advisor.settings import Settings


def test_openrouter_session_is_quota_safe_and_ignores_env(tmp_path: Path):
    settings = Settings(
        project_root=tmp_path,
        OPENROUTER_API_KEY='test-key',
        OPENROUTER_TRUST_ENV=False,
    )
    session = build_openrouter_session(settings)
    try:
        assert session.trust_env is False
        assert session.headers['Connection'] == 'close'
        assert session.headers['Accept-Encoding'] == 'identity'
        adapter = session.get_adapter('https://')
        assert adapter.max_retries.total == 0
    finally:
        session.close()
