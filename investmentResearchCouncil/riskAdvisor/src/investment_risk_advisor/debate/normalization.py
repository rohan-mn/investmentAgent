from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from investment_risk_advisor.advisor.schemas import RegistryAdvice
from investment_risk_advisor.debate.schemas import DebateReport


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []

    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)

    return output


def normalize_debate_report(
    raw: Mapping[str, Any] | DebateReport,
    advisor_raw: Mapping[str, Any] | RegistryAdvice,
) -> tuple[DebateReport, list[str]]:
    """Constrain a Bias Review to the Advisor's actual recommendations.

    Local models sometimes review additional high-risk funds even when
    instructed to challenge only the Advisor's recommendations. Extra
    challenges are discarded deterministically when every expected
    recommendation is present.

    Missing Advisor recommendation IDs remain a hard error because the
    review would be incomplete.
    """

    advisor = (
        advisor_raw
        if isinstance(advisor_raw, RegistryAdvice)
        else RegistryAdvice.model_validate(advisor_raw)
    )
    debate = (
        raw
        if isinstance(raw, DebateReport)
        else DebateReport.model_validate(raw)
    )

    expected_order = [
        item.recommendation_id
        for item in advisor.recommendations
    ]
    expected_map = {
        item.recommendation_id: item
        for item in advisor.recommendations
    }

    selected = {}
    extras: list[str] = []
    duplicates: list[str] = []

    for challenge in debate.recommendation_challenges:
        recommendation_id = challenge.recommendation_id

        if recommendation_id not in expected_map:
            extras.append(recommendation_id)
            continue

        if recommendation_id in selected:
            duplicates.append(recommendation_id)
            continue

        selected[recommendation_id] = challenge

    missing = [
        recommendation_id
        for recommendation_id in expected_order
        if recommendation_id not in selected
    ]
    if missing:
        raise ValueError(
            "Bias Review is incomplete. Missing Advisor "
            f"recommendation IDs: {missing}"
        )

    notes: list[str] = []
    normalized_challenges = []
    corrected_fund_ids: list[str] = []

    for recommendation_id in expected_order:
        challenge = selected[recommendation_id]
        expected_fund_ids = list(
            expected_map[recommendation_id].fund_ids
        )

        if set(challenge.fund_ids) != set(expected_fund_ids):
            corrected_fund_ids.append(recommendation_id)
            challenge = challenge.model_copy(
                update={"fund_ids": expected_fund_ids}
            )

        normalized_challenges.append(challenge)

    if extras:
        notes.append(
            "Discarded unsolicited challenges for non-Advisor "
            f"recommendations: {sorted(set(extras))}."
        )

    if duplicates:
        notes.append(
            "Discarded duplicate challenges for recommendation IDs: "
            f"{sorted(set(duplicates))}."
        )

    if corrected_fund_ids:
        notes.append(
            "Corrected fund_ids metadata to match the Advisor for "
            f"recommendations: {sorted(set(corrected_fund_ids))}."
        )

    limitations = _unique(
        notes + list(debate.limitations)
    )[:8]

    normalized = debate.model_copy(
        update={
            "recommendation_challenges": normalized_challenges,
            "limitations": limitations,
        }
    )

    # Revalidate the updated object, including list length constraints.
    return (
        DebateReport.model_validate(
            normalized.model_dump(mode="json")
        ),
        notes,
    )
