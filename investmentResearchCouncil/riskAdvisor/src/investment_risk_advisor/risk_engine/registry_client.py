from __future__ import annotations

from typing import Any

import httpx
import pandas as pd


class BackendClient:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            headers={"User-Agent": "investment-risk-advisor/1.0"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def list_funds(self) -> list[dict[str, Any]]:
        response = await self.client.get(
            f"{self.base_url}/api/v1/funds"
        )
        response.raise_for_status()
        return list(response.json()["funds"])

    async def history(
        self,
        fund_id: str,
        quote_currency: str,
        annual_risk_free_rate: float,
    ) -> tuple[dict[str, Any], pd.DataFrame]:
        response = await self.client.get(
            f"{self.base_url}/api/v1/funds/{fund_id}/history",
            params={
                "range": "max",
                "quote_currency": quote_currency,
                "normalize": "none",
                "interval": "1d",
                "annual_risk_free_rate": annual_risk_free_rate,
            },
        )
        response.raise_for_status()
        payload = response.json()
        rows = [
            {
                "timestamp": item["timestamp"],
                "value": item["value_quote"],
                "volume": item.get("volume"),
            }
            for item in payload.get("series", [])
        ]
        frame = pd.DataFrame(rows)
        if not frame.empty:
            frame["timestamp"] = pd.to_datetime(
                frame["timestamp"],
                utc=True,
                errors="coerce",
            )
            frame["value"] = pd.to_numeric(
                frame["value"],
                errors="coerce",
            )
            frame["volume"] = pd.to_numeric(
                frame["volume"],
                errors="coerce",
            )
            frame = (
                frame.dropna(subset=["timestamp", "value"])
                .sort_values("timestamp")
                .drop_duplicates("timestamp", keep="last")
                .reset_index(drop=True)
            )
        return payload, frame
