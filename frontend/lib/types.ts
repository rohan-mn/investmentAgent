export type Currency = "INR" | "USD";
export type RangeName = "1d" | "5d" | "1m" | "3m" | "6m" | "1y" | "3y" | "5y" | "10y";
export type Normalization = "none" | "base100";

export interface InstrumentInfo {
  id: string;
  name: string;
  category: string;
  instrument_type: "etf" | "mutual_fund" | "fund_of_fund" | "bond";
  market: "IN" | "US";
  exchange: string | null;
  native_currency: Currency;
  timezone: string;
  provider: "yahoo" | "mfapi";
  source_id: string | null;
  resolved_source_id: string | null;
  resolved_source_name: string | null;
  value_type: "adjusted_close" | "nav" | "bond_price";
  benchmark: string | null;
  notes: string | null;
  chartable?: boolean;
  availability_note: string | null;
}

export interface FundListResponse {
  count: number;
  funds: InstrumentInfo[];
}

export interface MarketPoint {
  timestamp: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  adjusted_close: number | null;
  nav: number | null;
  volume: number | null;
  distribution: number | null;
  value_native: number;
  currency_native: Currency;
  fx_rate: number;
  value_quote: number;
  currency_quote: Currency;
  normalized_value: number | null;
  source: "yahoo" | "mfapi";
}

export interface Metrics {
  total_return: number | null;
  cagr: number | null;
  annualized_volatility: number | null;
  max_drawdown: number | null;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  best_period_return: number | null;
  worst_period_return: number | null;
  observation_return_count: number;
}

export interface HistoryResponse {
  instrument: InstrumentInfo;
  query: {
    range: RangeName;
    requested_interval: string;
    actual_interval: string;
    quote_currency: Currency;
    normalization: Normalization;
  };
  coverage: {
    first_observation: string | null;
    last_observation: string | null;
    observation_count: number;
    intraday_available: boolean;
    ohlcv_available: boolean;
    nav_available: boolean;
    total_return_available: boolean;
  };
  latest: {
    timestamp: string;
    value_native: number;
    value_quote: number;
    currency_native: Currency;
    currency_quote: Currency;
    fx_rate: number;
  } | null;
  series: MarketPoint[];
  metrics: Metrics;
  warnings: string[];
  source_updated_at: string | null;
  api_generated_at: string;
}

export type ChartCheck = {
  fund: InstrumentInfo;
  status: "idle" | "loading" | "ok" | "warning" | "error" | "unavailable";
  history?: HistoryResponse;
  error?: string;
};
