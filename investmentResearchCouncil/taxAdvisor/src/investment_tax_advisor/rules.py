from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from .schemas import TaxCategory
from .settings import settings


@dataclass(frozen=True)
class Slab:
    lower: Decimal
    upper: Decimal | None
    rate: Decimal


@dataclass(frozen=True)
class TaxRulePack:
    raw: dict[str, Any]

    @property
    def rule_pack_id(self) -> str:
        return str(self.raw["rule_pack_id"])

    @property
    def tax_year(self) -> str:
        return str(self.raw["tax_year"])

    @property
    def slabs(self) -> list[Slab]:
        return [
            Slab(
                lower=Decimal(item["from"]),
                upper=Decimal(item["to"]) if item["to"] is not None else None,
                rate=Decimal(item["rate"]),
            )
            for item in self.raw["slabs"]
        ]

    def decimal(self, *path: str) -> Decimal:
        node: Any = self.raw
        for key in path:
            node = node[key]
        return Decimal(str(node))


class RulePackLoader:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings.rules_path

    def load(self) -> TaxRulePack:
        with self.path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if raw.get("tax_year") != "2026-27" or raw.get("regime") != "new":
            raise ValueError("This service currently supports only India Tax Year 2026-27 new regime.")
        return TaxRulePack(raw=raw)


class InstrumentTaxProfileRegistry:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings.instrument_profiles_path
        with self.path.open("r", encoding="utf-8") as handle:
            self.raw = json.load(handle)

    def resolve(self, fund_id: str, on_date: date) -> TaxCategory | None:
        profiles = self.raw.get("profiles", {}).get(fund_id, [])
        matches: list[dict[str, Any]] = []
        for profile in profiles:
            start = date.fromisoformat(profile["effective_from"])
            end = date.fromisoformat(profile["effective_to"]) if profile.get("effective_to") else None
            if start <= on_date and (end is None or on_date <= end):
                matches.append(profile)
        if len(matches) > 1:
            raise ValueError(f"Overlapping tax profiles for fund_id={fund_id!r} on {on_date}.")
        if not matches:
            return None
        return TaxCategory(matches[0]["tax_category"])

    def public_view(self) -> dict[str, Any]:
        return self.raw
