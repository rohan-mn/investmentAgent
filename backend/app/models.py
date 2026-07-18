from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Currency(StrEnum):
    INR = "INR"
    USD = "USD"


class Market(StrEnum):
    INDIA = "IN"
    US = "US"


class ProviderName(StrEnum):
    YAHOO = "yahoo"
    MFAPI = "mfapi"


class InstrumentType(StrEnum):
    ETF = "etf"
    MUTUAL_FUND = "mutual_fund"
    FUND_OF_FUND = "fund_of_fund"
    BOND = "bond"


class ValueType(StrEnum):
    ADJUSTED_CLOSE = "adjusted_close"
    NAV = "nav"
    BOND_PRICE = "bond_price"


class RangeName(StrEnum):
    ONE_DAY = "1d"
    FIVE_DAYS = "5d"
    ONE_MONTH = "1m"
    THREE_MONTHS = "3m"
    SIX_MONTHS = "6m"
    ONE_YEAR = "1y"
    THREE_YEARS = "3y"
    FIVE_YEARS = "5y"
    TEN_YEARS = "10y"
    MAX = "max"


class Normalization(StrEnum):
    NONE = "none"
    BASE_100 = "base100"


class IntervalName(StrEnum):
    AUTO = "auto"
    FIVE_MINUTES = "5m"
    FIFTEEN_MINUTES = "15m"
    THIRTY_MINUTES = "30m"
    ONE_HOUR = "1h"
    ONE_DAY = "1d"
    ONE_WEEK = "1wk"


class FundRegistryItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    category: str
    instrument_type: InstrumentType
    market: Market
    exchange: str | None = None
    native_currency: Currency
    timezone: str
    provider: ProviderName
    source_id: str | None = None
    search_query: str | None = None
    value_type: ValueType
    benchmark: str | None = None
    notes: str | None = None
    chartable: bool = True
    availability_note: str | None = None
    required_search_terms: list[str] = Field(default_factory=list)
    excluded_search_terms: list[str] = Field(default_factory=list)


class InstrumentInfo(BaseModel):
    id: str
    name: str
    category: str
    instrument_type: InstrumentType
    market: Market
    exchange: str | None
    native_currency: Currency
    timezone: str
    provider: ProviderName
    source_id: str | None
    resolved_source_id: str | None = None
    resolved_source_name: str | None = None
    value_type: ValueType
    benchmark: str | None
    notes: str | None
    chartable: bool
    availability_note: str | None


class QueryInfo(BaseModel):
    range: RangeName
    requested_interval: IntervalName
    actual_interval: str
    quote_currency: Currency
    normalization: Normalization


class Coverage(BaseModel):
    first_observation: datetime | None
    last_observation: datetime | None
    observation_count: int
    intraday_available: bool
    ohlcv_available: bool
    nav_available: bool
    total_return_available: bool


class MarketPoint(BaseModel):
    timestamp: datetime

    # Native-currency raw fields. Mutual funds return null for OHLCV.
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    adjusted_close: float | None = None
    nav: float | None = None
    volume: float | None = None
    distribution: float | None = None

    value_native: float
    currency_native: Currency
    fx_rate: float = Field(gt=0)
    value_quote: float
    currency_quote: Currency
    normalized_value: float | None = None
    source: ProviderName


class LatestPoint(BaseModel):
    timestamp: datetime
    value_native: float
    value_quote: float
    currency_native: Currency
    currency_quote: Currency
    fx_rate: float


class Metrics(BaseModel):
    total_return: float | None = None
    cagr: float | None = None
    annualized_volatility: float | None = None
    max_drawdown: float | None = None
    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    best_period_return: float | None = None
    worst_period_return: float | None = None
    observation_return_count: int = 0


class HistoryResponse(BaseModel):
    instrument: InstrumentInfo
    query: QueryInfo
    coverage: Coverage
    latest: LatestPoint | None
    series: list[MarketPoint]
    metrics: Metrics
    warnings: list[str] = Field(default_factory=list)
    source_updated_at: datetime | None = None
    api_generated_at: datetime


class FundListResponse(BaseModel):
    count: int
    funds: list[InstrumentInfo]


class CompareResponse(BaseModel):
    ids: list[str]
    range: RangeName
    quote_currency: Currency
    normalization: Normalization
    results: list[HistoryResponse]
    errors: dict[str, str] = Field(default_factory=dict)


class MFAPISearchResult(BaseModel):
    scheme_code: str
    scheme_name: str
    raw: dict[str, Any] | None = None
