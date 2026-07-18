"use client";

import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  CircleDollarSign,
  Database,
  Gauge,
  Grid2X2,
  LineChart as LineChartIcon,
  LoaderCircle,
  RefreshCw,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getFunds, getHealth, getHistory } from "@/lib/api";
import type {
  ChartCheck,
  Currency,
  FundListResponse,
  HistoryResponse,
  InstrumentInfo,
  MarketPoint,
  Normalization,
  RangeName,
} from "@/lib/types";

const RANGE_OPTIONS: RangeName[] = ["1d", "5d", "1m", "3m", "6m", "1y", "3y", "5y", "10y"];

const CATEGORY_LABELS: Record<string, string> = {
  direct_us_etf: "Direct US ETFs",
  india_equity_index: "India index funds",
  india_equity_active: "India active funds",
  india_international: "International via India",
  gold_commodities: "Gold & commodities",
  liquid_debt: "Liquid & debt",
};

const CATEGORY_ORDER = [
  "direct_us_etf",
  "india_equity_index",
  "india_equity_active",
  "india_international",
  "gold_commodities",
  "liquid_debt",
];

function formatMoney(value: number | null | undefined, currency: Currency): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: value >= 1000 ? 0 : 2,
  }).format(value);
}

function formatPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(digits);
}

function formatDate(value: string | null | undefined, includeTime = false): string {
  if (!value) return "—";
  const date = new Date(value);
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(includeTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}

function chartValue(point: MarketPoint, normalization: Normalization): number {
  return normalization === "base100" ? point.normalized_value ?? point.value_quote : point.value_quote;
}

function chartData(history: HistoryResponse): Array<{ timestamp: number; value: number }> {
  return history.series
    .map((point) => ({
      timestamp: new Date(point.timestamp).getTime(),
      value: chartValue(point, history.query.normalization),
    }))
    .filter((point) => Number.isFinite(point.timestamp) && Number.isFinite(point.value));
}

function chartHealth(history: HistoryResponse): { label: string; tone: "positive" | "warning" | "negative" } {
  if (history.series.length < 2) return { label: "Insufficient points", tone: "warning" };
  if (history.warnings.length > 0) return { label: "Loaded with warnings", tone: "warning" };
  return { label: "Chart healthy", tone: "positive" };
}


function isChartable(fund: InstrumentInfo): boolean {
  return fund.chartable !== false;
}

function compactAxis(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

function formatAxisDate(timestamp: number, range: RangeName): string {
  const date = new Date(timestamp);
  if (range === "1d") {
    return new Intl.DateTimeFormat("en-IN", { hour: "2-digit", minute: "2-digit" }).format(date);
  }
  if (range === "5d") {
    return new Intl.DateTimeFormat("en-IN", { weekday: "short", hour: "2-digit" }).format(date);
  }
  if (["1m", "3m", "6m"].includes(range)) {
    return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short" }).format(date);
  }
  return new Intl.DateTimeFormat("en-IN", { month: "short", year: "2-digit" }).format(date);
}

function CustomTooltip({
  active,
  payload,
  label,
  currency,
  normalization,
}: {
  active?: boolean;
  payload?: Array<{ value?: number }>;
  label?: number;
  currency: Currency;
  normalization: Normalization;
}) {
  if (!active || !payload?.[0] || label === undefined) return null;
  const value = payload[0].value;
  return (
    <div className="chart-tooltip">
      <span>{formatDate(new Date(label).toISOString(), true)}</span>
      <strong>
        {normalization === "base100" ? `${Number(value).toFixed(2)} index` : formatMoney(Number(value), currency)}
      </strong>
    </div>
  );
}

function StatusPill({ status }: { status: ChartCheck["status"] }) {
  if (status === "loading") {
    return (
      <span className="status-pill neutral">
        <LoaderCircle size={13} className="spin" /> Loading
      </span>
    );
  }
  if (status === "ok") {
    return (
      <span className="status-pill positive">
        <CheckCircle2 size={13} /> Healthy
      </span>
    );
  }
  if (status === "warning") {
    return (
      <span className="status-pill warning">
        <AlertTriangle size={13} /> Review
      </span>
    );
  }
  if (status === "error") {
    return (
      <span className="status-pill negative">
        <XCircle size={13} /> Failed
      </span>
    );
  }
  if (status === "unavailable") {
    return (
      <span className="status-pill neutral">
        <Database size={13} /> Not charted
      </span>
    );
  }
  return <span className="status-pill neutral">Not checked</span>;
}

async function mapWithConcurrency<T, R>(
  items: T[],
  concurrency: number,
  worker: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let cursor = 0;

  async function runWorker() {
    while (cursor < items.length) {
      const index = cursor;
      cursor += 1;
      results[index] = await worker(items[index], index);
    }
  }

  await Promise.all(Array.from({ length: Math.min(concurrency, items.length) }, runWorker));
  return results;
}

export function FundDashboard() {
  const [fundList, setFundList] = useState<FundListResponse | null>(null);
  const [selectedId, setSelectedId] = useState("qqq");
  const [range, setRange] = useState<RangeName>("3y");
  const [quoteCurrency, setQuoteCurrency] = useState<Currency>("INR");
  const [normalization, setNormalization] = useState<Normalization>("none");
  const [mode, setMode] = useState<"single" | "grid">("single");
  const [query, setQuery] = useState("");
  const [history, setHistory] = useState<HistoryResponse | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [checks, setChecks] = useState<ChartCheck[]>([]);
  const [runningChecks, setRunningChecks] = useState(false);
  const requestRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([getFunds(controller.signal), getHealth(controller.signal)])
      .then(([funds, online]) => {
        setFundList(funds);
        setApiOnline(online);
        setChecks(funds.funds.map((fund) => ({ fund, status: isChartable(fund) ? "idle" : "unavailable" })));
        const firstChartable = funds.funds.find((fund) => isChartable(fund));
        if (!funds.funds.some((fund) => fund.id === selectedId && isChartable(fund)) && firstChartable) {
          setSelectedId(firstChartable.id);
        }
      })
      .catch((error: unknown) => {
        setApiOnline(false);
        setHistoryError(error instanceof Error ? error.message : "Unable to load funds");
      });
    return () => controller.abort();
  }, []);

  const loadSelectedHistory = useCallback(async () => {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoadingHistory(true);
    setHistoryError(null);

    try {
      const result = await getHistory({
        fundId: selectedId,
        range,
        quoteCurrency,
        normalize: normalization,
        signal: controller.signal,
      });
      setHistory(result);
      setApiOnline(true);
    } catch (error) {
      if (controller.signal.aborted) return;
      setHistory(null);
      setHistoryError(error instanceof Error ? error.message : "Unable to load chart");
    } finally {
      if (!controller.signal.aborted) setLoadingHistory(false);
    }
  }, [selectedId, range, quoteCurrency, normalization]);

  useEffect(() => {
    if (mode === "single" && selectedId) void loadSelectedHistory();
    return () => requestRef.current?.abort();
  }, [mode, selectedId, range, quoteCurrency, normalization, loadSelectedHistory]);

  const groupedFunds = useMemo(() => {
    const funds = fundList?.funds ?? [];
    const normalizedQuery = query.trim().toLowerCase();
    const filtered = normalizedQuery
      ? funds.filter((fund) =>
          `${fund.name} ${fund.id} ${fund.category} ${fund.benchmark ?? ""}`.toLowerCase().includes(normalizedQuery),
        )
      : funds;

    return CATEGORY_ORDER.map((category) => ({
      category,
      label: CATEGORY_LABELS[category] ?? category,
      funds: filtered.filter((fund) => fund.category === category),
    })).filter((group) => group.funds.length > 0);
  }, [fundList, query]);

  const selectedFund = useMemo(
    () => fundList?.funds.find((fund) => fund.id === selectedId) ?? null,
    [fundList, selectedId],
  );

  const data = useMemo(() => (history ? chartData(history) : []), [history]);
  const isPositive = (history?.metrics.total_return ?? 0) >= 0;
  const health = history ? chartHealth(history) : null;

  const runAllChecks = useCallback(async () => {
    if (!fundList || runningChecks) return;
    setRunningChecks(true);
    const chartableFunds = fundList.funds.filter((fund) => isChartable(fund));
    setChecks(
      fundList.funds.map((fund) => ({
        fund,
        status: isChartable(fund) ? "loading" : "unavailable",
      })),
    );

    const results = await mapWithConcurrency(chartableFunds, 4, async (fund) => {
      try {
        const result = await getHistory({
          fundId: fund.id,
          range,
          quoteCurrency,
          normalize: normalization,
        });
        const status: ChartCheck["status"] =
          result.series.length < 2 || result.warnings.length > 0 ? "warning" : "ok";
        const check: ChartCheck = { fund, status, history: result };
        setChecks((current) => current.map((item) => (item.fund.id === fund.id ? check : item)));
        return check;
      } catch (error) {
        const check: ChartCheck = {
          fund,
          status: "error",
          error: error instanceof Error ? error.message : "Unknown error",
        };
        setChecks((current) => current.map((item) => (item.fund.id === fund.id ? check : item)));
        return check;
      }
    });

    const resultById = new Map(results.map((result) => [result.fund.id, result]));
    setChecks(
      fundList.funds.map((fund) =>
        isChartable(fund)
          ? resultById.get(fund.id) ?? { fund, status: "error", error: "Check did not complete" }
          : { fund, status: "unavailable" },
      ),
    );
    setRunningChecks(false);
  }, [fundList, runningChecks, range, quoteCurrency, normalization]);

  const summary = useMemo(
    () => ({
      healthy: checks.filter((check) => check.status === "ok").length,
      warning: checks.filter((check) => check.status === "warning").length,
      failed: checks.filter((check) => check.status === "error").length,
      unavailable: checks.filter((check) => check.status === "unavailable").length,
      completed: checks.filter((check) => ["ok", "warning", "error"].includes(check.status)).length,
    }),
    [checks],
  );

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">
            <Sparkles size={18} />
          </div>
          <div>
            <strong>FundScope</strong>
            <span>Chart verification</span>
          </div>
        </div>

        <div className={`api-state ${apiOnline === false ? "offline" : ""}`}>
          <Server size={15} />
          <div>
            <strong>{apiOnline === null ? "Checking API" : apiOnline ? "Backend connected" : "Backend offline"}</strong>
            <span>{process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}</span>
          </div>
        </div>

        <label className="search-box">
          <Search size={16} />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search funds" />
        </label>

        <nav className="fund-navigation" aria-label="Fund list">
          {groupedFunds.map((group) => (
            <section key={group.category} className="fund-group">
              <h2>{group.label}</h2>
              {group.funds.map((fund) => (
                <button
                  key={fund.id}
                  className={`fund-nav-item ${selectedId === fund.id ? "active" : ""} ${!isChartable(fund) ? "unavailable" : ""}`}
                  disabled={!isChartable(fund)}
                  title={!isChartable(fund) ? fund.availability_note ?? "Chart source is not configured" : undefined}
                  onClick={() => {
                    setSelectedId(fund.id);
                    setMode("single");
                  }}
                >
                  <span className="fund-symbol">{fund.name.slice(0, 2).toUpperCase()}</span>
                  <span className="fund-nav-copy">
                    <strong>{fund.name}</strong>
                    <small>{isChartable(fund) ? `${fund.market} · ${fund.instrument_type.replaceAll("_", " ")}` : "Select an exact tranche to chart"}</small>
                  </span>
                </button>
              ))}
            </section>
          ))}
        </nav>

        <div className="sidebar-note">
          <ShieldCheck size={16} />
          <span>Uses only backend-provided values. Missing fields remain visible as unavailable.</span>
        </div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Investment data QA</p>
            <h1>{mode === "single" ? "Fund chart explorer" : "All-funds chart matrix"}</h1>
          </div>
          <div className="mode-switch" role="tablist" aria-label="Dashboard view">
            <button className={mode === "single" ? "active" : ""} onClick={() => setMode("single")}>
              <LineChartIcon size={16} /> Single fund
            </button>
            <button className={mode === "grid" ? "active" : ""} onClick={() => setMode("grid")}>
              <Grid2X2 size={16} /> Check all
            </button>
          </div>
        </header>

        <div className="mobile-fund-select">
          <label>
            Fund
            <span className="select-shell">
              <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
                {(fundList?.funds ?? []).map((fund) => (
                  <option key={fund.id} value={fund.id} disabled={!isChartable(fund)}>
                    {fund.name}{isChartable(fund) ? "" : " — not configured"}
                  </option>
                ))}
              </select>
              <ChevronDown size={16} />
            </span>
          </label>
        </div>

        <section className="control-card">
          <div className="range-control" aria-label="Chart period">
            {RANGE_OPTIONS.map((option) => (
              <button key={option} className={range === option ? "active" : ""} onClick={() => setRange(option)}>
                {option.toUpperCase()}
              </button>
            ))}
          </div>
          <div className="secondary-controls">
            <label>
              Currency
              <span className="select-shell compact">
                <select value={quoteCurrency} onChange={(event) => setQuoteCurrency(event.target.value as Currency)}>
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                </select>
                <ChevronDown size={14} />
              </span>
            </label>
            <label>
              View
              <span className="select-shell compact">
                <select value={normalization} onChange={(event) => setNormalization(event.target.value as Normalization)}>
                  <option value="none">Price / NAV</option>
                  <option value="base100">Base 100</option>
                </select>
                <ChevronDown size={14} />
              </span>
            </label>
          </div>
        </section>

        {mode === "single" ? (
          <SingleFundView
            selectedFund={selectedFund}
            history={history}
            data={data}
            error={historyError}
            loading={loadingHistory}
            isPositive={isPositive}
            health={health}
            quoteCurrency={quoteCurrency}
            normalization={normalization}
            onRetry={loadSelectedHistory}
          />
        ) : (
          <AllFundsView
            checks={checks}
            summary={summary}
            running={runningChecks}
            range={range}
            quoteCurrency={quoteCurrency}
            normalization={normalization}
            onRun={runAllChecks}
            onOpenFund={(fundId) => {
              setSelectedId(fundId);
              setMode("single");
            }}
          />
        )}
      </section>
    </main>
  );
}

function SingleFundView({
  selectedFund,
  history,
  data,
  error,
  loading,
  isPositive,
  health,
  quoteCurrency,
  normalization,
  onRetry,
}: {
  selectedFund: InstrumentInfo | null;
  history: HistoryResponse | null;
  data: Array<{ timestamp: number; value: number }>;
  error: string | null;
  loading: boolean;
  isPositive: boolean;
  health: { label: string; tone: "positive" | "warning" | "negative" } | null;
  quoteCurrency: Currency;
  normalization: Normalization;
  onRetry: () => void;
}) {
  return (
    <>
      <section className="hero-card">
        <div className="fund-hero-header">
          <div className="fund-identity">
            <div className="fund-logo">{(selectedFund?.name ?? "Fund").slice(0, 2).toUpperCase()}</div>
            <div>
              <div className="instrument-tags">
                <span>{selectedFund?.market === "US" ? "US market" : "India market"}</span>
                <span>{selectedFund?.provider ?? "provider"}</span>
                <span>{selectedFund?.value_type.replaceAll("_", " ") ?? "value"}</span>
              </div>
              <h2>{selectedFund?.name ?? "Select a fund"}</h2>
              <p>{selectedFund?.benchmark ?? "Historical fund performance"}</p>
            </div>
          </div>
          {health ? <span className={`status-pill ${health.tone}`}>{health.label}</span> : null}
        </div>

        {loading ? (
          <div className="chart-state">
            <LoaderCircle className="spin" size={28} />
            <strong>Loading historical observations</strong>
            <span>Fetching and preparing the selected range.</span>
          </div>
        ) : error ? (
          <div className="chart-state error-state">
            <XCircle size={30} />
            <strong>Chart could not be generated</strong>
            <span>{error}</span>
            <button onClick={onRetry}><RefreshCw size={15} /> Retry</button>
          </div>
        ) : history && data.length > 0 ? (
          <>
            <div className="headline-row">
              <div>
                <span className="headline-label">Latest value</span>
                <strong className="headline-value">
                  {normalization === "base100"
                    ? `${data.at(-1)?.value.toFixed(2)} index`
                    : formatMoney(history.latest?.value_quote, quoteCurrency)}
                </strong>
              </div>
              <div className={`return-block ${isPositive ? "positive-text" : "negative-text"}`}>
                <span>{formatPercent(history.metrics.total_return)}</span>
                <small>{history.query.range.toUpperCase()} return</small>
              </div>
            </div>

            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data} margin={{ top: 18, right: 8, left: 2, bottom: 0 }}>
                  <defs>
                    <linearGradient id="fundArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={isPositive ? "#67e8c1" : "#ff8e8e"} stopOpacity={0.26} />
                      <stop offset="96%" stopColor={isPositive ? "#67e8c1" : "#ff8e8e"} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="rgba(255,255,255,0.055)" vertical={false} />
                  <XAxis
                    dataKey="timestamp"
                    type="number"
                    domain={["dataMin", "dataMax"]}
                    tickFormatter={(value) => formatAxisDate(value, history.query.range)}
                    minTickGap={44}
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: "#71808c", fontSize: 11 }}
                  />
                  <YAxis
                    width={56}
                    domain={["auto", "auto"]}
                    tickFormatter={compactAxis}
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: "#71808c", fontSize: 11 }}
                  />
                  <Tooltip
                    content={<CustomTooltip currency={quoteCurrency} normalization={normalization} />}
                    cursor={{ stroke: "rgba(255,255,255,0.18)", strokeDasharray: "4 4" }}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke={isPositive ? "#67e8c1" : "#ff8e8e"}
                    strokeWidth={2.2}
                    fill="url(#fundArea)"
                    dot={false}
                    activeDot={{ r: 4, strokeWidth: 0, fill: isPositive ? "#b8ffe9" : "#ffd0d0" }}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </>
        ) : (
          <div className="chart-state">
            <Database size={28} />
            <strong>No chart points returned</strong>
            <span>Try another range or inspect the provider mapping.</span>
          </div>
        )}
      </section>

      {history ? (
        <>
          <section className="metric-grid">
            <MetricCard icon={<Activity size={18} />} label="CAGR" value={formatPercent(history.metrics.cagr)} />
            <MetricCard icon={<Gauge size={18} />} label="Volatility" value={formatPercent(history.metrics.annualized_volatility)} />
            <MetricCard icon={<BarChart3 size={18} />} label="Max drawdown" value={formatPercent(history.metrics.max_drawdown)} negative />
            <MetricCard icon={<CircleDollarSign size={18} />} label="Sharpe ratio" value={formatNumber(history.metrics.sharpe_ratio)} />
          </section>

          <section className="data-quality-card">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Verification details</p>
                <h3>Chart data quality</h3>
              </div>
              <span className="freshness">Generated {formatDate(history.api_generated_at, true)}</span>
            </div>
            <div className="quality-grid">
              <QualityItem label="Observations" value={history.coverage.observation_count.toLocaleString("en-IN")} />
              <QualityItem label="First point" value={formatDate(history.coverage.first_observation)} />
              <QualityItem label="Last point" value={formatDate(history.coverage.last_observation)} />
              <QualityItem label="Actual interval" value={history.query.actual_interval} />
              <QualityItem label="Native currency" value={history.instrument.native_currency} />
              <QualityItem label="Provider" value={history.instrument.provider.toUpperCase()} />
              <QualityItem label="OHLCV available" value={history.coverage.ohlcv_available ? "Yes" : "No"} />
              <QualityItem label="NAV available" value={history.coverage.nav_available ? "Yes" : "No"} />
            </div>
            {history.warnings.length > 0 ? (
              <div className="warning-list">
                {history.warnings.map((warning) => (
                  <div key={warning}><AlertTriangle size={15} /> {warning}</div>
                ))}
              </div>
            ) : null}
          </section>
        </>
      ) : null}
    </>
  );
}

function MetricCard({ icon, label, value, negative = false }: { icon: React.ReactNode; label: string; value: string; negative?: boolean }) {
  return (
    <article className="metric-card">
      <div className="metric-icon">{icon}</div>
      <span>{label}</span>
      <strong className={negative ? "negative-text" : ""}>{value}</strong>
    </article>
  );
}

function QualityItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="quality-item">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function AllFundsView({
  checks,
  summary,
  running,
  range,
  quoteCurrency,
  normalization,
  onRun,
  onOpenFund,
}: {
  checks: ChartCheck[];
  summary: { healthy: number; warning: number; failed: number; unavailable: number; completed: number };
  running: boolean;
  range: RangeName;
  quoteCurrency: Currency;
  normalization: Normalization;
  onRun: () => void;
  onOpenFund: (fundId: string) => void;
}) {
  return (
    <>
      <section className="qa-summary-card">
        <div>
          <p className="eyebrow">Automated visual smoke test</p>
          <h2>Verify every fund chart</h2>
          <p>Loads each history endpoint with four concurrent requests and flags missing, sparse, warning, or failed series.</p>
        </div>
        <button className="primary-button" onClick={onRun} disabled={running}>
          {running ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={16} />}
          {running ? "Checking funds" : summary.completed > 0 ? "Run checks again" : "Check all charts"}
        </button>
        <div className="summary-stats">
          <SummaryStat label="Healthy" value={summary.healthy} tone="positive" />
          <SummaryStat label="Review" value={summary.warning} tone="warning" />
          <SummaryStat label="Failed" value={summary.failed} tone="negative" />
          <SummaryStat label="Not charted" value={summary.unavailable} tone="neutral" />
          <SummaryStat label="Completed" value={summary.completed} tone="neutral" />
        </div>
      </section>

      <section className="chart-matrix">
        {checks.map((check) => {
          const data = check.history ? chartData(check.history) : [];
          const positive = (check.history?.metrics.total_return ?? 0) >= 0;
          return (
            <article key={check.fund.id} className={`mini-chart-card ${check.status === "error" ? "has-error" : ""} ${check.status === "unavailable" ? "is-unavailable" : ""}`}>
              <div className="mini-card-header">
                <div>
                  <span>{CATEGORY_LABELS[check.fund.category] ?? check.fund.category}</span>
                  <h3>{check.fund.name}</h3>
                </div>
                <StatusPill status={check.status} />
              </div>

              {check.status === "unavailable" ? (
                <div className="mini-placeholder unavailable-state">
                  <Database size={22} />
                  <span>{check.fund.availability_note ?? "Chart source is not configured for this instrument."}</span>
                </div>
              ) : check.status === "loading" || check.status === "idle" ? (
                <div className="mini-placeholder">
                  {check.status === "loading" ? <LoaderCircle size={22} className="spin" /> : <LineChartIcon size={22} />}
                  <span>{check.status === "loading" ? "Loading series" : "Awaiting check"}</span>
                </div>
              ) : check.status === "error" ? (
                <div className="mini-placeholder error-state">
                  <XCircle size={22} />
                  <span>{check.error}</span>
                </div>
              ) : data.length > 0 ? (
                <>
                  <div className="mini-chart-meta">
                    <strong>
                      {normalization === "base100"
                        ? `${data.at(-1)?.value.toFixed(2)} index`
                        : formatMoney(check.history?.latest?.value_quote, quoteCurrency)}
                    </strong>
                    <span className={positive ? "positive-text" : "negative-text"}>
                      {formatPercent(check.history?.metrics.total_return)}
                    </span>
                  </div>
                  <div className="mini-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data} margin={{ top: 6, right: 2, bottom: 0, left: 2 }}>
                        <Line
                          type="monotone"
                          dataKey="value"
                          stroke={positive ? "#67e8c1" : "#ff8e8e"}
                          strokeWidth={1.8}
                          dot={false}
                          isAnimationActive={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mini-card-footer">
                    <span>{check.history?.coverage.observation_count ?? 0} points · {range.toUpperCase()}</span>
                    <button onClick={() => onOpenFund(check.fund.id)}>Open chart</button>
                  </div>
                </>
              ) : (
                <div className="mini-placeholder"><Database size={22} /><span>No observations</span></div>
              )}
            </article>
          );
        })}
      </section>
    </>
  );
}

function SummaryStat({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className={`summary-stat ${tone}`}>
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}
