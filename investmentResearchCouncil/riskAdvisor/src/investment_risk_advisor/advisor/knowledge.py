from __future__ import annotations

import json
from pathlib import Path


class PrincipleLibrary:
    def __init__(self, path: Path) -> None:
        self.items = json.loads(path.read_text(encoding="utf-8"))

    def select_for_fund(self, report: dict, limit: int = 8) -> list[dict]:
        tags = {"all", report["risk_score"]["risk_class"]}
        tags.update(report["risk_score"].get("flags", []))
        if report["data_quality"].get("history_years", 0) < 1:
            tags.add("short_history")
        if report["instrument_type"] == "fund_of_fund":
            tags.add("fund_of_fund")
        if report.get("benchmark_label"):
            tags.add("index")
        scored = []
        for item in self.items:
            overlap = len(tags.intersection(item.get("tags", [])))
            if overlap:
                scored.append((overlap, item["id"], item))
        return [item for _, _, item in sorted(scored, reverse=True)[:limit]]

    def select_for_registry(self, limit: int = 10) -> list[dict]:
        preferred = {
            "defensive_diversification",
            "costs_compound",
            "broad_market_default",
            "diversify_across_drivers",
            "tracking_matters",
            "unmeasured_is_not_zero",
            "room_for_error",
            "past_performance_is_weak",
            "product_structure_matters",
            "behavior_over_intelligence",
        }
        selected = [item for item in self.items if item["id"] in preferred]
        return selected[:limit]
