from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from itertools import combinations

import pandas as pd

from .schemas import (
    CategoryRanking,
    ComparisonReport,
    CorrelationPair,
    DuplicateGroup,
    FundRiskReport,
)


def _strength(correlation: float) -> str:
    absolute = abs(correlation)
    if absolute >= 0.97:
        return "very_high"
    if absolute >= 0.90:
        return "high"
    if absolute >= 0.75:
        return "moderate"
    return "low"


def build_comparisons(
    run_id: str,
    reports: list[FundRiskReport],
    return_series: dict[str, pd.Series],
) -> ComparisonReport:
    correlations: list[CorrelationPair] = []
    for fund_a, fund_b in combinations(sorted(return_series), 2):
        aligned = pd.concat(
            [
                return_series[fund_a].rename("a"),
                return_series[fund_b].rename("b"),
            ],
            axis=1,
            join="inner",
        ).dropna()
        if len(aligned) < 60:
            continue
        corr = float(aligned["a"].corr(aligned["b"]))
        if not pd.notna(corr):
            continue
        if abs(corr) >= 0.75:
            correlations.append(
                CorrelationPair(
                    fund_a=fund_a,
                    fund_b=fund_b,
                    observations=int(len(aligned)),
                    correlation=round(corr, 6),
                    strength=_strength(corr),
                )
            )
    correlations.sort(key=lambda item: abs(item.correlation), reverse=True)

    benchmark_map: dict[str, list[str]] = defaultdict(list)
    for report in reports:
        if report.benchmark_label:
            benchmark_map[report.benchmark_label.casefold()].append(report.fund_id)

    same_benchmark: list[DuplicateGroup] = []
    for key, ids in benchmark_map.items():
        if len(ids) >= 2:
            label = next(
                report.benchmark_label
                for report in reports
                if report.fund_id == ids[0]
            )
            same_benchmark.append(
                DuplicateGroup(
                    fund_ids=sorted(ids),
                    reason="registry_entries_share_the_same_benchmark_label",
                    benchmark=label,
                )
            )

    likely_duplicates: list[DuplicateGroup] = []
    for group in same_benchmark:
        pair_values = [
            item.correlation
            for item in correlations
            if item.fund_a in group.fund_ids and item.fund_b in group.fund_ids
        ]
        likely_duplicates.append(
            DuplicateGroup(
                fund_ids=group.fund_ids,
                reason=(
                    "same_benchmark_and_high_return_correlation"
                    if pair_values and min(pair_values) >= 0.90
                    else "same_benchmark_label_requires_holdings_and_cost_review"
                ),
                benchmark=group.benchmark,
                minimum_pair_correlation=min(pair_values) if pair_values else None,
            )
        )

    categories: dict[str, list[FundRiskReport]] = defaultdict(list)
    for report in reports:
        categories[report.category].append(report)

    rankings: list[CategoryRanking] = []
    for category, items in sorted(categories.items()):
        rankings.append(
            CategoryRanking(
                category=category,
                by_lowest_risk=[
                    item.fund_id
                    for item in sorted(items, key=lambda report: report.risk_score.score)
                ],
                by_quality_score=[
                    item.fund_id
                    for item in sorted(
                        items,
                        key=lambda report: report.risk_score.quality_score,
                        reverse=True,
                    )
                ],
            )
        )

    return ComparisonReport(
        run_id=run_id,
        generated_at=datetime.now(UTC),
        correlations=correlations,
        same_benchmark_groups=same_benchmark,
        likely_duplicate_groups=likely_duplicates,
        category_rankings=rankings,
        warnings=[
            "Correlation does not prove holdings overlap.",
            "Same benchmark labels do not account for fees, taxes, tracking difference, liquidity or product structure.",
        ],
    )
