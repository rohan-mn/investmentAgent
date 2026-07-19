from __future__ import annotations

import json
import math
from typing import Any

from .knowledge import PrincipleLibrary


FUND_ROW_LEGEND = [
    'id',
    'name',
    'category',
    'instrument_type',
    'market',
    'benchmark',
    'registry_description',
    'objective',
    'intended_role',
    'primary_exposure',
    'key_tradeoffs',
    'scenario_use',
    'risk_class',
    'risk_score',
    'risk_level',
    'quality_score',
    'observations',
    'history_years',
    'cagr',
    'return_1y',
    'return_3y',
    'return_5y',
    'volatility',
    'downside_deviation',
    'max_drawdown',
    'current_drawdown',
    'var95',
    'cvar95',
    'skewness',
    'excess_kurtosis',
    'ulcer_index',
    'sharpe',
    'sortino',
    'calmar',
    'flags',
    'unmeasured_risks',

]

LOCAL_FUND_ROW_LEGEND = [
    'id',
    'name',
    'category',
    'benchmark',
    'intended_role',
    'primary_exposure',
    'risk_score',
    'risk_level',
    'quality_score',
    'history_years',
    'cagr',
    'return_1y',
    'return_3y',
    'volatility',
    'max_drawdown',
    'cvar95',
    'sharpe',
    'flags',
]

LOCAL_DETAIL_LEGEND = [
    'id',
    'objective',
    'key_tradeoff',
    'scenario_use',
]


def load_product_profiles(path) -> dict[str, dict]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding='utf-8'))
    return payload.get('profiles', {})


def _round(value: Any, digits: int = 4):
    if value is None or isinstance(value, (str, bool, list, dict)):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if not math.isfinite(number):
        return None
    return round(number, digits)


def estimate_tokens(payload: Any) -> int:
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    return max(1, math.ceil(len(raw) / 4))


def _fallback_profile(report: dict) -> dict:
    benchmark = report.get('benchmark_label') or 'its stated benchmark or mandate'
    market = report.get('market') or 'its target market'
    instrument = report.get('instrument_type') or 'fund'
    risk_class = report.get('risk_score', {}).get('risk_class', 'unknown')
    return {
        'objective': f'Provide {market} exposure through a {instrument}, linked to {benchmark}.',
        'role': f'Role must be inferred cautiously from risk class {risk_class}.',
        'primary_exposure': benchmark,
        'key_tradeoffs': [
            'Fund-specific costs, holdings, tracking and liquidity are not available.',
            'Historical price behavior is not a complete product description.',
        ],
        'scenario_use': 'Use only after confirming the product objective, costs and underlying holdings.',
    }


def _fund_row(report: dict, product_profiles: dict[str, dict]) -> list[Any]:
    trailing = report.get('returns', {}).get('trailing_returns', {})
    score = report['risk_score']
    risk = report.get('risk', {})
    adjusted = report.get('risk_adjusted', {})
    quality = report.get('data_quality', {})
    profile = product_profiles.get(report['fund_id']) or _fallback_profile(report)
    return [
        report['fund_id'],
        report['name'],
        report['category'],
        report['instrument_type'],
        report['market'],
        report.get('benchmark_label'),
        report.get('description')
        or report.get('registry_metadata', {}).get('description')
        or report.get('registry_metadata', {}).get('investment_objective')
        or report.get('registry_metadata', {}).get('objective'),
        profile.get('objective'),
        profile.get('role'),
        profile.get('primary_exposure'),
        profile.get('key_tradeoffs', []),
        profile.get('scenario_use'),
        score['risk_class'],
        _round(score.get('score'), 2),
        score.get('level', 'unknown'),
        _round(score.get('quality_score'), 2),
        quality.get('return_observation_count'),
        _round(quality.get('history_years'), 2),
        _round(report.get('returns', {}).get('cagr')),
        _round(trailing.get('1y')),
        _round(trailing.get('3y')),
        _round(trailing.get('5y')),
        _round(risk.get('annualized_volatility')),
        _round(risk.get('downside_deviation')),
        _round(risk.get('max_drawdown')),
        _round(risk.get('current_drawdown')),
        _round(risk.get('historical_var_95')),
        _round(risk.get('historical_cvar_95')),
        _round(risk.get('skewness')),
        _round(risk.get('excess_kurtosis')),
        _round(risk.get('ulcer_index')),
        _round(adjusted.get('sharpe_ratio')),
        _round(adjusted.get('sortino_ratio')),
        _round(adjusted.get('calmar_ratio')),
        score.get('flags', []),
        score.get('unmeasured_risks', []),
    ]


def _compact_comparisons(comparison: dict | None) -> dict:
    comparison = comparison or {}
    correlations = sorted(
        comparison.get('correlations', []),
        key=lambda item: abs(item.get('correlation', 0)),
        reverse=True,
    )[:30]
    return {
        'correlation_legend': ['fund_a', 'fund_b', 'correlation', 'observations'],
        'correlations': [
            [
                item['fund_a'],
                item['fund_b'],
                _round(item.get('correlation')),
                item.get('observations'),
            ]
            for item in correlations
        ],
        'same_benchmark_groups': comparison.get('same_benchmark_groups', []),
        'likely_duplicate_groups': comparison.get('likely_duplicate_groups', []),
        'category_rankings': comparison.get('category_rankings', []),
        'warnings': comparison.get('warnings', []),
    }


def _local_core_row(row: list[Any]) -> list[Any]:
    index = {name: FUND_ROW_LEGEND.index(name) for name in LOCAL_FUND_ROW_LEGEND}
    output = [row[index[name]] for name in LOCAL_FUND_ROW_LEGEND]
    flags_index = LOCAL_FUND_ROW_LEGEND.index('flags')
    output[flags_index] = list(output[flags_index] or [])[:2]
    return output


def _local_detail_row(row: list[Any]) -> list[Any]:
    return [
        row[FUND_ROW_LEGEND.index('id')],
        str(row[FUND_ROW_LEGEND.index('objective')] or '')[:120],
        str((row[FUND_ROW_LEGEND.index('key_tradeoffs')] or [''])[0])[:100],
        str(row[FUND_ROW_LEGEND.index('scenario_use')] or '')[:100],
    ]


def _selected_detail_ids(rows: list[list[Any]], comparison: dict | None) -> set[str]:
    id_index = FUND_ROW_LEGEND.index('id')
    risk_index = FUND_ROW_LEGEND.index('risk_score')
    quality_index = FUND_ROW_LEGEND.index('quality_score')
    selected = {
        row[id_index]
        for row in sorted(rows, key=lambda item: item[risk_index], reverse=True)[:6]
    }
    selected.update(
        row[id_index]
        for row in sorted(rows, key=lambda item: item[quality_index], reverse=True)[:6]
    )
    for group in (comparison or {}).get('likely_duplicate_groups', [])[:6]:
        selected.update(group.get('fund_ids', [])[:4])
    return selected


def _local_registry_context(
    rows: list[list[Any]],
    comparison: dict | None,
    library: PrincipleLibrary,
    max_tokens: int,
) -> dict[str, Any]:
    core_rows = [_local_core_row(row) for row in rows]
    selected = _selected_detail_ids(rows, comparison)
    id_index = FUND_ROW_LEGEND.index('id')
    detail_rows = [
        _local_detail_row(row)
        for row in rows
        if row[id_index] in selected
    ][:12]
    compact_comparison = _compact_comparisons(comparison)
    compact_comparison['correlations'] = compact_comparison['correlations'][:8]
    compact_comparison['category_rankings'] = []
    compact_comparison['warnings'] = []
    context = {
        'v': 4,
        'mode': 'local_compact',
        'scope': {
            'portfolio_available': False,
            'user_goals_available': False,
            'all_registry_funds_are_in_scope': True,
            'advice_mode': 'conditional_scenarios_not_personalised_allocations',
            'prohibited': ['exact_allocation_percentages', 'trade_execution'],
        },
        'fund_row_legend': LOCAL_FUND_ROW_LEGEND,
        'fund_rows': core_rows,
        'fund_detail_legend': LOCAL_DETAIL_LEGEND,
        'fund_detail_rows': detail_rows,
        'comparisons': compact_comparison,
        'principle_ids': [
            item['id'] for item in library.select_for_registry(limit=6)
        ],
        'decision_requirements': [
            'recommend_distinct_roles_not_only_lowest_risk',
            'compare_near_duplicates',
            'cite_supplied_metrics',
            'include_small_INR_scenario',
            'explain_rejected_alternatives',
        ],
    }
    estimated = estimate_tokens(context)
    if estimated > max_tokens:
        context['fund_detail_rows'] = context['fund_detail_rows'][:6]
        context['comparisons']['correlations'] = context['comparisons']['correlations'][:4]
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        # Preserve every fund. Remove only secondary prose and flags.
        context['fund_detail_rows'] = []
        context['comparisons']['correlations'] = []
        flags_index = LOCAL_FUND_ROW_LEGEND.index('flags')
        for row in context['fund_rows']:
            row[flags_index] = []
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        # Last local fallback: retain every fund and the metrics needed for a
        # decision, while dropping display names and long category strings.
        compact_legend = [
            'id', 'benchmark', 'intended_role', 'risk_score', 'risk_level',
            'quality_score', 'history_years', 'cagr', 'return_1y',
            'volatility', 'max_drawdown', 'cvar95', 'sharpe',
        ]
        old_legend = context['fund_row_legend']
        indexes = [old_legend.index(name) for name in compact_legend]
        context['fund_rows'] = [
            [row[index] for index in indexes] for row in context['fund_rows']
        ]
        context['fund_row_legend'] = compact_legend
        context['comparisons'] = {
            'same_benchmark_groups': compact_comparison.get('same_benchmark_groups', []),
            'likely_duplicate_groups': compact_comparison.get('likely_duplicate_groups', []),
        }
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        raise ValueError(
            f'Local compact advisor context is still {estimated} estimated tokens, '
            f'above LOCAL_ADVISOR_INPUT_TOKEN_LIMIT={max_tokens}. Increase '
            'OLLAMA_CONTEXT_LENGTH and LOCAL_ADVISOR_INPUT_TOKEN_LIMIT together.'
        )
    context['estimated_input_tokens'] = estimated
    return context


def compact_registry_context(
    reports: list[dict],
    comparison: dict | None,
    library: PrincipleLibrary,
    product_profiles: dict[str, dict] | None = None,
    max_tokens: int = 12000,
) -> dict[str, Any]:
    product_profiles = product_profiles or {}
    rows = [_fund_row(report, product_profiles) for report in reports]
    risk_score_index = FUND_ROW_LEGEND.index('risk_score')
    rows.sort(key=lambda row: row[risk_score_index], reverse=True)

    if max_tokens <= 5000:
        return _local_registry_context(rows, comparison, library, max_tokens)

    context = {
        'v': 3,
        'scope': {
            'portfolio_available': False,
            'user_goals_available': False,
            'all_registry_funds_are_in_scope': True,
            'advice_mode': 'conditional_scenarios_not_personalised_allocations',
            'prohibited': ['exact_allocation_percentages', 'trade_execution'],
        },
        'fund_row_legend': FUND_ROW_LEGEND,
        'fund_rows': rows,
        'comparisons': _compact_comparisons(comparison),
        'principles': [
            [item['id'], item['principle']]
            for item in library.select_for_registry(limit=8)
        ],
        'decision_requirements': [
            'recommend_funds_for_distinct_roles_not_only_lowest_risk',
            'compare_near_duplicate_funds',
            'cite_metrics_and_product_profiles',
            'include_small_hypothetical_INR_scenario_per_recommendation',
            'explain_why_alternatives_were_not_preferred',
        ],
    }
    estimated = estimate_tokens(context)
    if estimated > max_tokens:
        context['principles'] = [[item[0]] for item in context['principles']]
        context['comparisons']['correlations'] = context['comparisons']['correlations'][:15]
        context['comparisons']['warnings'] = []
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        description_index = FUND_ROW_LEGEND.index('registry_description')
        objective_index = FUND_ROW_LEGEND.index('objective')
        tradeoff_index = FUND_ROW_LEGEND.index('key_tradeoffs')
        scenario_index = FUND_ROW_LEGEND.index('scenario_use')
        for row in context['fund_rows']:
            if row[description_index] is not None:
                row[description_index] = str(row[description_index])[:140]
            row[objective_index] = str(row[objective_index])[:120]
            row[tradeoff_index] = list(row[tradeoff_index])[:1]
            row[scenario_index] = str(row[scenario_index])[:120]
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        raise ValueError(
            f'Compact advisor context is still {estimated} estimated tokens, '
            f'above ADVISOR_INPUT_TOKEN_LIMIT={max_tokens}.'
        )
    context['estimated_input_tokens'] = estimated
    return context


def compact_fund_context(
    report: dict,
    comparison: dict | None,
    library: PrincipleLibrary,
    product_profiles: dict[str, dict] | None = None,
    max_tokens: int = 5000,
) -> dict[str, Any]:
    fund_id = report['fund_id']
    product_profiles = product_profiles or {}
    comp = _compact_comparisons(comparison)
    related = [
        item for item in comp['correlations']
        if fund_id in {item[0], item[1]}
    ][:10]
    duplicate = [
        item for item in comp['likely_duplicate_groups']
        if fund_id in item.get('fund_ids', [])
    ]
    context = {
        'scope': {
            'portfolio_available': False,
            'advice_mode': 'conditional_scenario',
            'prohibited_output': 'exact allocation percentages or trade execution',
        },
        'fund_row_legend': FUND_ROW_LEGEND,
        'fund_row': _fund_row(report, product_profiles),
        'related_correlations': related,
        'duplicate_groups': duplicate,
        'principles': library.select_for_fund(report, limit=6),
    }
    estimated = estimate_tokens(context)
    if estimated > max_tokens:
        context['principles'] = [
            {'id': item['id'], 'principle': item['principle']}
            for item in context['principles'][:4]
        ]
        estimated = estimate_tokens(context)
    context['estimated_input_tokens'] = estimated
    return context


def compact_debate_context(
    advisor_report: dict,
    registry_context: dict,
    max_tokens: int = 7000,
) -> dict[str, Any]:
    clean_advisor = {
        key: value
        for key, value in advisor_report.items()
        if key not in {'_cache', '_stored', '_generation', 'generated_at'}
    }
    advisor_text = json.dumps(clean_advisor, ensure_ascii=False)
    rows = registry_context['fund_rows']
    legend = registry_context['fund_row_legend']
    id_index = legend.index('id')
    risk_index = legend.index('risk_score')
    quality_index = legend.index('quality_score')
    mentioned = {
        row[id_index]
        for row in rows
        if row[id_index] in advisor_text
    }
    mentioned.update(
        row[id_index]
        for row in sorted(rows, key=lambda item: item[risk_index], reverse=True)[:6]
    )
    mentioned.update(
        row[id_index]
        for row in sorted(rows, key=lambda item: item[quality_index], reverse=True)[:6]
    )
    evidence_rows = [row for row in rows if row[id_index] in mentioned]
    context = {
        'v': 4,
        'task': 'challenge_each_advisor_recommendation',
        'advisor': clean_advisor,
        'fund_row_legend': legend,
        'evidence_rows': evidence_rows,
        'fund_detail_legend': registry_context.get('fund_detail_legend', []),
        'fund_detail_rows': [
            row for row in registry_context.get('fund_detail_rows', [])
            if row and row[0] in mentioned
        ],
        'comparisons': registry_context.get('comparisons', {}),
        'rules': [
            'recommendation_ids_must_match_advisor',
            'preserve_supported_claims',
            'challenge_unsupported_certainty',
            'correlation_is_not_holdings_overlap',
            'historical_metrics_are_not_forecasts',
            'test_each_simple_scenario_for_failure',
            'missing_cost_and_holdings_data_can_change_selection',
        ],
    }
    estimated = estimate_tokens(context)
    if estimated > max_tokens:
        comparisons = context.get('comparisons', {})
        if isinstance(comparisons, dict):
            comparisons['correlations'] = comparisons.get('correlations', [])[:5]
            comparisons['category_rankings'] = []
            comparisons['warnings'] = []
        context['fund_detail_rows'] = context['fund_detail_rows'][:6]
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        context['evidence_rows'] = evidence_rows[:10]
        context['fund_detail_rows'] = []
        context['comparisons'] = {
            'same_benchmark_groups': registry_context.get('comparisons', {}).get(
                'same_benchmark_groups', []
            ),
            'likely_duplicate_groups': registry_context.get('comparisons', {}).get(
                'likely_duplicate_groups', []
            ),
        }
        estimated = estimate_tokens(context)
    if estimated > max_tokens:
        raise ValueError(
            f'Compact debate context is {estimated} estimated tokens, '
            f'above DEBATE_INPUT_TOKEN_LIMIT={max_tokens}.'
        )
    context['estimated_input_tokens'] = estimated
    return context
