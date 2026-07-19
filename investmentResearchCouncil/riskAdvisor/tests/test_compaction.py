from pathlib import Path

from investment_risk_advisor.advisor.context_builder import (
    compact_debate_context,
    compact_registry_context,
)
from investment_risk_advisor.advisor.knowledge import PrincipleLibrary


def make_report(index: int) -> dict:
    return {
        'fund_id': f'f{index}',
        'name': f'Fund {index}',
        'category': 'direct_us_etf',
        'instrument_type': 'etf',
        'market': 'US',
        'benchmark_label': 'Index',
        'data_quality': {'return_observation_count': 1000, 'history_years': 5},
        'returns': {
            'cagr': 0.1,
            'trailing_returns': {'1y': 0.1, '3y': 0.3, '5y': 0.5},
        },
        'risk': {
            'annualized_volatility': 0.2,
            'downside_deviation': 0.1,
            'max_drawdown': -0.3,
            'current_drawdown': -0.05,
            'historical_var_95': -0.02,
            'historical_cvar_95': -0.03,
            'skewness': -0.2,
            'excess_kurtosis': 1.0,
            'ulcer_index': 0.08,
        },
        'risk_adjusted': {'sharpe_ratio': 0.5, 'sortino_ratio': 0.8, 'calmar_ratio': 0.4},
        'risk_score': {
            'risk_class': 'broad_equity',
            'score': 40 + index,
            'level': 'high',
            'quality_score': 60,
            'flags': ['equity_market_risk'],
            'unmeasured_risks': ['expense_ratio_and_total_cost'],
        },
    }


def test_24_funds_fit_compact_budget():
    library = PrincipleLibrary(Path('knowledge/principles.json'))
    context = compact_registry_context(
        [make_report(i) for i in range(24)],
        None,
        library,
        max_tokens=12000,
    )
    assert len(context['fund_rows']) == 24
    assert context['estimated_input_tokens'] < 12000


def test_debate_context_keeps_named_funds():
    library = PrincipleLibrary(Path('knowledge/principles.json'))
    registry = compact_registry_context(
        [make_report(i) for i in range(24)], None, library, max_tokens=12000
    )
    debate = compact_debate_context(
        {'highest_risk_funds': ['f23'], 'summary': 'f23 is highest risk'},
        registry,
        max_tokens=7000,
    )
    assert any(row[0] == 'f23' for row in debate['evidence_rows'])


def test_24_funds_fit_local_compact_budget():
    library = PrincipleLibrary(Path('knowledge/principles.json'))
    context = compact_registry_context(
        [make_report(i) for i in range(24)],
        None,
        library,
        max_tokens=3000,
    )
    assert len(context['fund_rows']) == 24
    assert context['estimated_input_tokens'] <= 3000
    assert context['mode'] == 'local_compact'
