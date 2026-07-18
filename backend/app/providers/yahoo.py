import asyncio
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from app.exceptions import ProviderError


CANONICAL_COLUMNS = [
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "adjusted_close",
    "nav",
    "volume",
    "distribution",
    "value_native",
    "source",
]


def _download_sync(
    symbol: str,
    start: datetime,
    end: datetime,
    interval: str,
) -> pd.DataFrame:
    # Yahoo's end date is exclusive for daily data, hence the small buffer.
    request_end = end + timedelta(days=1)
    return yf.download(
        tickers=symbol,
        start=start,
        end=request_end,
        interval=interval,
        auto_adjust=False,
        actions=True,
        repair=False,
        progress=False,
        threads=False,
        group_by="column",
        multi_level_index=False,
        timeout=20,
    )


def _flatten_columns(raw: pd.DataFrame) -> pd.DataFrame:
    if isinstance(raw.columns, pd.MultiIndex):
        if raw.columns.nlevels == 2:
            raw.columns = [str(col[0]) for col in raw.columns]
        else:
            raw.columns = ["_".join(map(str, col)) for col in raw.columns]
    return raw


async def fetch_yahoo_history(
    symbol: str,
    start: datetime,
    end: datetime,
    interval: str,
) -> pd.DataFrame:
    try:
        raw = await asyncio.to_thread(
            _download_sync,
            symbol,
            start,
            end,
            interval,
        )
    except Exception as exc:  # yfinance raises several provider-specific errors
        raise ProviderError(f"Yahoo download failed for {symbol}: {exc}") from exc

    if raw is None or raw.empty:
        raise ProviderError(
            f"Yahoo returned no history for {symbol}. Verify the symbol and range."
        )

    raw = _flatten_columns(raw.copy())
    raw.index.name = "timestamp"
    raw = raw.reset_index()
    raw.columns = [
        str(column).strip().lower().replace(" ", "_")
        for column in raw.columns
    ]

    timestamp_column = "timestamp"
    if timestamp_column not in raw.columns:
        timestamp_column = "datetime" if "datetime" in raw.columns else "date"

    frame = pd.DataFrame()
    frame["timestamp"] = pd.to_datetime(
        raw[timestamp_column], utc=True, errors="coerce"
    )

    column_map = {
        "open": "open",
        "high": "high",
        "low": "low",
        "close": "close",
        "adj_close": "adjusted_close",
        "volume": "volume",
        "dividends": "distribution",
    }

    for source_column, target_column in column_map.items():
        if source_column in raw.columns:
            frame[target_column] = pd.to_numeric(
                raw[source_column], errors="coerce"
            )
        else:
            frame[target_column] = pd.NA

    frame["nav"] = pd.NA
    frame["value_native"] = frame["adjusted_close"].fillna(frame["close"])
    frame["source"] = "yahoo"

    frame = frame.dropna(subset=["timestamp", "value_native"])
    if frame.empty:
        raise ProviderError(f"Yahoo returned no usable price rows for {symbol}.")

    return frame[CANONICAL_COLUMNS].sort_values("timestamp").reset_index(drop=True)
