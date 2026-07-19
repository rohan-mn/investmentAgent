from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from investment_risk_advisor.advisor.context_builder import (
    FUND_ROW_LEGEND,
    compact_registry_context,
    load_product_profiles,
)
from investment_risk_advisor.advisor.knowledge import PrincipleLibrary
from investment_risk_advisor.advisor.schemas import RegistryAdvice
from investment_risk_advisor.debate.schemas import DebateReport


def recommendation(recommendation_id: str, fund_id: str) -> dict:
    return {
        'recommendation_id': recommendation_id,
        'fund_ids': [fund_id],
        'decision': 'consider',
        'portfolio_role': 'broad equity core',
        'conviction': 'medium',
        'advice': f'Consider {fund_id} only after checking costs and access.',
        'why_this_choice': [
            'It offers broader diversification than the thematic alternatives.',
            'Its historical drawdown was lower than the concentrated alternatives.',
        ],
        'evidence': [
            {
                'fund_id': fund_id,
                'metric': 'risk_score',
                'value': '36.2',
                'interpretation': 'Moderate relative historical and structural risk.',
            },
            {
                'fund_id': fund_id,
                'metric': 'max_drawdown',
                'value': '-24.0%',
                'interpretation': 'A meaningful temporary loss remains possible.',
            },
        ],
        'tradeoffs': ['USD exposure and product costs still require review.'],
        'alternatives_considered': [
            {
                'fund_id': 'qqq',
                'why_not_preferred': 'More concentrated growth exposure.',
            }
        ],
        'simple_scenario': {
            'investor_situation': 'A hypothetical investor already has emergency cash.',
            'goal': 'Build long-term diversified US equity exposure.',
            'time_horizon': '10 years or longer',
            'example_amount': '₹10,000 invested as a one-time example',
            'how_the_advice_applies': 'Use one broad-market vehicle instead of several near-duplicates.',
            'what_could_go_wrong': 'A market decline could temporarily reduce the value by several thousand rupees.',
        },
        'conditions_that_would_change_advice': [
            'A materially higher total cost than a comparable fund.'
        ],
    }


def test_advisor_contract_requires_decisions_evidence_and_scenarios() -> None:
    payload = {
        'decision_summary': 'Use broad funds for core roles and defer concentrated funds.',
        'recommendations': [
            recommendation('core-us', 'voo'),
            recommendation('core-india', 'uti-nifty-50-index'),
        ],
        'defer_or_avoid': [],
        'redundancy_actions': ['Choose one of VOO, IVV and SPY after checking costs.'],
        'important_missing_facts': ['Expense ratios and taxation.'],
        'principles_applied': ['broad_market_default'],
        'limitations': ['No personal portfolio was supplied.'],
        'not_personalized': True,
    }

    report = RegistryAdvice.model_validate(payload)

    assert report.recommendations[0].simple_scenario.example_amount.startswith('₹')
    assert len(report.recommendations[0].evidence) >= 2
    assert report.recommendations[0].alternatives_considered


def test_duplicate_recommendation_ids_are_rejected() -> None:
    payload = {
        'decision_summary': 'test',
        'recommendations': [
            recommendation('same', 'voo'),
            recommendation('same', 'uti-nifty-50-index'),
        ],
    }

    with pytest.raises(ValidationError):
        RegistryAdvice.model_validate(payload)


def test_bias_review_challenges_every_advisor_recommendation() -> None:
    advisor_ids = {'core-us', 'core-india'}
    payload = {
        'overall_verdict': 'The core idea is reasonable, but wrapper and cost facts are missing.',
        'recommendation_challenges': [
            {
                'recommendation_id': item,
                'fund_ids': ['voo' if item == 'core-us' else 'uti-nifty-50-index'],
                'verdict': 'partially_supported',
                'what_the_advisor_got_right': ['Broad exposure can reduce concentration.'],
                'counterarguments': ['Costs and taxation could change the preferred wrapper.'],
                'overlooked_alternatives': ['An India-domiciled wrapper may be easier to operate.'],
                'scenario_failure_case': 'The investor needs the money during a drawdown.',
                'evidence_or_fact_needed': ['Current expense ratio and tax treatment.'],
                'revised_advice': 'Compare total cost and access before preferring the named fund.',
            }
            for item in sorted(advisor_ids)
        ],
        'strongest_bull_case': 'Broad exposure and long horizon can support the recommendation.',
        'strongest_bear_case': 'Missing cost and tax data can reverse the selection.',
        'cross_cutting_biases': ['Preference for funds with cleaner price history.'],
        'unresolved_questions': ['Which wrapper has the lowest after-tax cost?'],
        'confidence': 0.72,
        'limitations': ['No personal suitability profile.'],
        'not_personalized': True,
    }

    debate = DebateReport.model_validate(payload)
    assert {item.recommendation_id for item in debate.recommendation_challenges} == advisor_ids


def test_registry_context_includes_product_objective_and_backend_description() -> None:
    project_root = Path(__file__).resolve().parents[1]
    library = PrincipleLibrary(project_root / 'knowledge/principles.json')
    profiles = load_product_profiles(project_root / 'config/fund_research_profiles.json')
    report = {
        'fund_id': 'voo',
        'name': 'Vanguard S&P 500 ETF',
        'description': 'Backend description: tracks large US companies.',
        'registry_metadata': {},
        'category': 'direct_us_etf',
        'instrument_type': 'etf',
        'market': 'US',
        'benchmark_label': 'S&P 500',
        'data_quality': {'return_observation_count': 1000, 'history_years': 5},
        'returns': {'cagr': 0.1, 'trailing_returns': {}},
        'risk': {},
        'risk_adjusted': {},
        'risk_score': {
            'risk_class': 'broad_equity',
            'score': 35,
            'level': 'moderate',
            'quality_score': 70,
            'flags': [],
            'unmeasured_risks': [],
        },
    }

    context = compact_registry_context(
        [report],
        None,
        library,
        profiles,
        max_tokens=12000,
    )
    row = context['fund_rows'][0]

    assert row[FUND_ROW_LEGEND.index('registry_description')].startswith('Backend description')
    assert 'S&P 500' in row[FUND_ROW_LEGEND.index('objective')]
    assert context['decision_requirements']
