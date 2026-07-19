'use client';

import Link from 'next/link';
import {
  AlertTriangle,
  ArrowLeft,
  BrainCircuit,
  Check,
  ChevronDown,
  CircleGauge,
  Database,
  Gauge,
  LoaderCircle,
  RefreshCw,
  Scale,
  Server,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import {
  getBackendHealth,
  getCouncilBudget,
  getCouncilHealth,
  getLatestCouncil,
  refreshCouncil,
  recoverCouncilOutputs,
  retryCouncilAdvisor,
  retryCouncilDebate,
} from '@/lib/council-api';
import type {
  BudgetStatus,
  CouncilResult,
  RiskRow,
} from '@/lib/council-types';

import styles from './CouncilPanel.module.css';

type TabName = 'overview' | 'advisor' | 'debate' | 'risk';
type ConnectionState = 'checking' | 'online' | 'offline';

function formatPercent(value: number | null, digits = 1): string {
  if (value === null || !Number.isFinite(value)) {
    return '—';
  }

  return `${(value * 100).toFixed(digits)}%`;
}

function formatNumber(value: number | null, digits = 2): string {
  if (value === null || !Number.isFinite(value)) {
    return '—';
  }

  return value.toFixed(digits);
}

function formatDate(value: string | undefined): string {
  if (!value) {
    return '—';
  }

  const date = new Date(value);

  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

function titleCase(value: string): string {
  return value
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function CompactList({
  items,
  empty = 'Nothing reported.',
  limit,
}: {
  items: string[] | undefined;
  empty?: string;
  limit?: number;
}) {
  const visible = limit ? items?.slice(0, limit) : items;

  if (!visible?.length) {
    return <p className={styles.emptyCopy}>{empty}</p>;
  }

  return (
    <ul className={styles.compactList}>
      {visible.map((item, index) => (
        <li key={`${item}-${index}`}>
          <span className={styles.listDot} />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function ConnectionPill({
  label,
  state,
}: {
  label: string;
  state: ConnectionState;
}) {
  return (
    <span
      className={[
        styles.connectionPill,
        state === 'online'
          ? styles.connectionOnline
          : state === 'offline'
            ? styles.connectionOffline
            : styles.connectionChecking,
      ].join(' ')}
    >
      <span className={styles.connectionDot} />
      {label}
    </span>
  );
}

function BudgetCard({
  provider,
  value,
}: {
  provider: string;
  value: BudgetStatus['providers'][string];
}) {
  const fraction =
    value.budget > 0 ? Math.min(1, value.used / value.budget) : 0;

  return (
    <article className={styles.budgetCard}>
      <div className={styles.budgetHeader}>
        <div>
          <span className={styles.miniLabel}>Daily Hermes-run budget</span>
          <strong>{titleCase(provider)}</strong>
        </div>
        <span className={styles.remainingBadge}>
          {value.remaining} left
        </span>
      </div>

      <div className={styles.budgetTrack}>
        <span
          className={styles.budgetFill}
          style={{
            width: `${fraction * 100}%`,
          }}
        />
      </div>

      <div className={styles.budgetMeta}>
        <span>
          {value.used}/{value.budget} agent runs
        </span>
        <span>
          ~{value.input_estimated_tokens.toLocaleString('en-IN')} input tokens
        </span>
      </div>
    </article>
  );
}

function WorkflowStep({
  number,
  icon,
  title,
  detail,
  tone,
}: {
  number: string;
  icon: React.ReactNode;
  title: string;
  detail: string;
  tone: 'risk' | 'advisor' | 'debate';
}) {
  return (
    <article className={`${styles.workflowStep} ${styles[tone]}`}>
      <div className={styles.workflowIcon}>{icon}</div>
      <div>
        <span className={styles.stepNumber}>Step {number}</span>
        <strong>{title}</strong>
        <p>{detail}</p>
      </div>
    </article>
  );
}

function StepStatus({
  name,
  status,
  cached,
  profile,
  runtime,
}: {
  name: string;
  status: string;
  cached?: boolean;
  profile?: string;
  runtime?: string;
}) {
  const complete = status === 'completed' || status === 'success';

  return (
    <div className={styles.stepStatus}>
      <span
        className={`${styles.stepStatusIcon} ${
          complete ? styles.stepStatusComplete : styles.stepStatusNeutral
        }`}
      >
        {complete ? <Check size={12} /> : <CircleGauge size={12} />}
      </span>
      <span>
        <strong>{titleCase(name)}</strong>
        <small>
          {titleCase(status)}
          {cached ? ' · cache reused' : ''}
          {profile ? ` · ${profile}` : ''}
          {runtime ? ` · ${titleCase(runtime)}` : ''}
        </small>
      </span>
    </div>
  );
}

function RiskBadge({ row }: { row: RiskRow }) {
  const tone =
    row.risk_score >= 80
      ? styles.riskExtreme
      : row.risk_score >= 60
        ? styles.riskHigh
        : row.risk_score >= 40
          ? styles.riskModerate
          : styles.riskLow;

  return (
    <span className={`${styles.riskBadge} ${tone}`}>
      {row.risk_score.toFixed(1)} · {titleCase(row.risk_level)}
    </span>
  );
}

export function CouncilPanel() {
  const [result, setResult] = useState<CouncilResult | null>(null);
  const [budget, setBudget] = useState<BudgetStatus | null>(null);
  const [backendState, setBackendState] =
    useState<ConnectionState>('checking');
  const [councilState, setCouncilState] =
    useState<ConnectionState>('checking');
  const [running, setRunning] = useState(false);
  const [recovering, setRecovering] = useState(false);
  const [retryingAdvisor, setRetryingAdvisor] = useState(false);
  const [retryingDebate, setRetryingDebate] = useState(false);
  const [force, setForce] = useState(false);
  const [tab, setTab] = useState<TabName>('overview');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const [backend, council, latest, currentBudget] =
        await Promise.allSettled([
          getBackendHealth(),
          getCouncilHealth(),
          getLatestCouncil(),
          getCouncilBudget(),
        ]);

      if (cancelled) {
        return;
      }

      setBackendState(
        backend.status === 'fulfilled' && backend.value
          ? 'online'
          : 'offline',
      );
      setCouncilState(
        council.status === 'fulfilled' &&
          council.value.status === 'ok'
          ? 'online'
          : 'offline',
      );

      if (latest.status === 'fulfilled') {
        setResult(latest.value);
      }

      if (currentBudget.status === 'fulfilled') {
        setBudget(currentBudget.value);
      }

      if (council.status === 'rejected') {
        setError(
          'Council API is not reachable on port 8010. Start council-risk-api and reload this page.',
        );
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, []);

  const allServicesOnline =
    backendState === 'online' && councilState === 'online';

  const resultStatus = useMemo(() => {
    if (!result) {
      return null;
    }

    return result.status === 'success'
      ? {
          label: 'Council completed',
          tone: styles.statusSuccess,
        }
      : {
          label: 'Completed with warnings',
          tone: styles.statusWarning,
        };
  }, [result]);

  async function runCouncil() {
    if (running) {
      return;
    }

    if (!allServicesOnline) {
      setError(
        'Both the data backend and Council API must be connected before analysis can run.',
      );
      return;
    }

    setRunning(true);
    setError(null);
    setTab('overview');

    try {
      const next = await refreshCouncil(force);
      setResult(next);
      setBudget(next.budget);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Council analysis failed.',
      );
    } finally {
      setRunning(false);

      try {
        setBudget(await getCouncilBudget());
      } catch {
        // Keep the last budget snapshot if a refresh fails.
      }
    }
  }



async function recoverExistingOutputs() {
  if (recovering || running || retryingAdvisor || retryingDebate) {
    return;
  }

  if (councilState !== 'online') {
    setError('Council API must be connected before recovery can run.');
    return;
  }

  setRecovering(true);
  setError(null);

  try {
    const next = await recoverCouncilOutputs();
    setResult(next);
    setBudget(next.budget);
    setTab(next.advisor ? 'advisor' : 'overview');
  } catch (reason) {
    setError(
      reason instanceof Error
        ? reason.message
        : 'Local Hermes-output recovery failed.',
    );
  } finally {
    setRecovering(false);
  }
}


async function retryAdvisorOnly() {
  if (retryingAdvisor || running) {
    return;
  }

  if (councilState !== 'online') {
    setError('Council API must be connected before the Advisor can retry.');
    return;
  }

  setRetryingAdvisor(true);
  setError(null);

  try {
    const next = await retryCouncilAdvisor(false);
    setResult(next);
    setBudget(next.budget);
    setTab('advisor');
  } catch (reason) {
    setError(
      reason instanceof Error
        ? reason.message
        : 'Advisor retry failed.',
    );
  } finally {
    setRetryingAdvisor(false);

    try {
      setBudget(await getCouncilBudget());
    } catch {
      // Keep the previous budget snapshot.
    }
  }
}


async function retryDebateOnly() {
  if (retryingDebate || running) {
    return;
  }

  if (councilState !== 'online') {
    setError('Council API must be connected before the bias review can retry.');
    return;
  }

  setRetryingDebate(true);
  setError(null);

  try {
    const next = await retryCouncilDebate(false);
    setResult(next);
    setBudget(next.budget);
    setTab('debate');
  } catch (reason) {
    setError(
      reason instanceof Error
        ? reason.message
        : 'Bias-review retry failed.',
    );
  } finally {
    setRetryingDebate(false);

    try {
      setBudget(await getCouncilBudget());
    } catch {
      // Keep the previous budget snapshot.
    }
  }
}

  const tabs: Array<{
    id: TabName;
    label: string;
  }> = [
    { id: 'overview', label: 'Overview' },
    { id: 'advisor', label: 'Advisor' },
    { id: 'debate', label: 'Bias review' },
    { id: 'risk', label: 'Risk table' },
  ];

  return (
    <main className={styles.page}>
      <div className={styles.pageInner}>
        <header className={styles.header}>
          <div>
            <Link className={styles.backLink} href="/">
              <ArrowLeft size={14} />
              Back to fund charts
            </Link>

            <p className={styles.eyebrow}>
              <ShieldCheck size={14} />
              Investment research council
            </p>

            <h1>Risk, advice and challenge—in one controlled run.</h1>

            <p className={styles.lead}>
              The Risk Engine calculates every metric without an LLM.
              The Advisor interprets the compact result. The bias-review
              agent then challenges the Advisor before anything is shown
              as a conclusion.
            </p>
          </div>

          <div className={styles.connectionGroup}>
            <ConnectionPill
              label="Data backend"
              state={backendState}
            />
            <ConnectionPill
              label="Council API"
              state={councilState}
            />
          </div>
        </header>

        <section className={styles.controlCard}>
          <div className={styles.controlMain}>
            <div className={styles.controlHeading}>
              <div>
                <p className={styles.eyebrow}>Full council workflow</p>
                <h2>
                  {result
                    ? 'Refresh the complete analysis'
                    : 'Run your first council analysis'}
                </h2>
                <p>
                  One click recalculates fund risk, reuses unchanged AI
                  outputs from cache, and displays the Advisor beside its
                  strongest counterarguments.
                </p>
              </div>

              <button
                className={styles.primaryButton}
                type="button"
                onClick={() => void runCouncil()}
                disabled={running || !allServicesOnline}
              >
                {running ? (
                  <LoaderCircle
                    className={styles.spin}
                    size={16}
                  />
                ) : (
                  <RefreshCw size={16} />
                )}
                {running
                  ? 'Running council analysis'
                  : result
                    ? 'Refresh all analysis'
                    : 'Run council analysis'}
              </button>
            </div>

            <div className={styles.workflowGrid}>
              <WorkflowStep
                number="1"
                icon={<Gauge size={18} />}
                title="Risk Engine"
                detail="Deterministic calculations across all chartable funds. No AI request."
                tone="risk"
              />
              <WorkflowStep
                number="2"
                icon={<BrainCircuit size={18} />}
                title="Investment Advisor"
                detail="A named Hermes Advisor profile runs only when the evidence snapshot changed."
                tone="advisor"
              />
              <WorkflowStep
                number="3"
                icon={<Scale size={18} />}
                title="Bias review"
                detail="A separate Hermes Bias Review profile challenges each recommendation."
                tone="debate"
              />
            </div>
          </div>

          <aside className={styles.controlAside}>
            <div className={styles.serviceChecklist}>
              <h3>Before you run</h3>

              <div>
                <Server size={15} />
                <span>
                  <strong>Backend on port 8000</strong>
                  <small>
                    {backendState === 'online'
                      ? 'Connected'
                      : backendState === 'checking'
                        ? 'Checking connection'
                        : 'Not reachable'}
                  </small>
                </span>
              </div>

              <div>
                <Database size={15} />
                <span>
                  <strong>Council API on port 8010</strong>
                  <small>
                    {councilState === 'online'
                      ? 'Connected'
                      : councilState === 'checking'
                        ? 'Checking connection'
                        : 'Not reachable'}
                  </small>
                </span>
              </div>

              <div>
                <Sparkles size={15} />
                <span>
                  <strong>Quota-safe mode</strong>
                  <small>
                    Cache is used unless the evidence changed.
                  </small>
                </span>
              </div>
            </div>

            <details className={styles.advanced}>
              <summary>
                Advanced request controls
                <ChevronDown size={14} />
              </summary>

              <label className={styles.forceControl}>
                <input
                  type="checkbox"
                  checked={force}
                  onChange={(event) =>
                    setForce(event.target.checked)
                  }
                />
                <span>
                  <strong>Force new LLM calls</strong>
                  <small>
                    Ignores cache and starts fresh Hermes tasks. Each profile is capped at four model turns.
                  </small>
                </span>
              </label>
            </details>
          </aside>
        </section>

        {error ? (
          <div className={styles.errorBanner} role="alert">
            <AlertTriangle size={18} />
            <div>
              <strong>Action required</strong>
              <span>{error}</span>
            </div>
          </div>
        ) : null}

        {budget ? (
          <section className={styles.budgetSection}>
            <div className={styles.sectionTitle}>
              <div>
                <p className={styles.eyebrow}>Usage guardrail</p>
                <h2>Local daily agent-run budget</h2>
              </div>
              <p>
                Each named profile is capped at four turns per run; cache hits use no Hermes run.
              </p>
            </div>

            <div className={styles.budgetGrid}>
              {Object.entries(budget.providers).map(
                ([provider, value]) => (
                  <BudgetCard
                    key={provider}
                    provider={provider}
                    value={value}
                  />
                ),
              )}
            </div>
          </section>
        ) : null}

        {running ? (
          <section className={styles.runningCard}>
            <LoaderCircle
              className={styles.spin}
              size={22}
            />
            <div>
              <strong>Running the complete council workflow</strong>
              <p>
                Risk calculations run first. Cached Advisor and Debate
                outputs are reused automatically when their evidence
                snapshots are unchanged.
              </p>
            </div>
          </section>
        ) : null}

        {!result && !running ? (
          <section className={styles.emptyState}>
            <div className={styles.emptyIcon}>
              <ShieldCheck size={28} />
            </div>
            <div>
              <p className={styles.eyebrow}>Ready for first run</p>
              <h2>No council analysis has been generated yet.</h2>
              <p>
                Start both APIs, then select <strong>Run council analysis</strong>.
                The results will remain available here and unchanged AI
                conclusions will be loaded from cache.
              </p>
            </div>
          </section>
        ) : null}

        {result ? (
          <>
            <section className={styles.resultHeader}>
              <div>
                <span
                  className={`${styles.resultStatus} ${
                    resultStatus?.tone ?? ''
                  }`}
                >
                  <span />
                  {resultStatus?.label}
                </span>

                <h2>Latest council result</h2>

                <p>
                  Completed {formatDate(result.finished_at)} ·{' '}
                  {result.risk_rows?.length ?? 0} fund risk reports
                </p>
              </div>

              <div className={styles.stepStatuses}>
                {Object.entries(result.steps).map(
                  ([name, step]) => (
                    <StepStatus
                      key={name}
                      name={name}
                      status={step.status}
                      cached={step.cached}
                      profile={step.profile}
                      runtime={step.runtime}
                    />
                  ),
                )}
              </div>
            </section>

            {result.errors?.length ? (
              <details className={styles.warningPanel}>
                <summary>
                  <TriangleAlert size={15} />
                  {result.errors.length} workflow warning
                  {result.errors.length === 1 ? '' : 's'}
                  <ChevronDown size={14} />
                </summary>
                <CompactList items={result.errors} />
              </details>
            ) : null}

            {['error', 'fallback', 'skipped'].includes(
              result.steps?.advisor?.status ?? '',
            ) || ['error', 'fallback', 'skipped'].includes(
              result.steps?.debate?.status ?? '',
            ) ? (
              <section className={styles.recoveryNotice}>
                <div>
                  <Database size={18} />
                  <span>
                    <strong>Recover any completed Hermes output first</strong>
                    <small>
                      Scans prior task workspaces and SQLite for valid output from
                      this evidence snapshot. This starts no Hermes agent and uses
                      zero provider requests.
                    </small>
                  </span>
                </div>
                <button
                  type="button"
                  className={styles.recoveryButton}
                  onClick={() => void recoverExistingOutputs()}
                  disabled={recovering}
                >
                  {recovering ? (
                    <LoaderCircle className={styles.spin} size={15} />
                  ) : (
                    <Database size={15} />
                  )}
                  {recovering ? 'Recovering saved output' : 'Recover saved output · 0 requests'}
                </button>
              </section>
            ) : null}

            {['error', 'fallback'].includes(
              result.steps?.advisor?.status ?? '',
            ) ? (
              <section className={styles.debateFailure}>
                <div>
                  <BrainCircuit size={18} />
                  <span>
                    <strong>Advisor did not complete for the latest risk snapshot</strong>
                    <small>
                      The previous successful Advisor report is shown when available.
                      Retry only the Advisor step; the Risk Engine and Debate will not run.
                    </small>
                  </span>
                </div>
                <button
                  type="button"
                  className={styles.secondaryButton}
                  onClick={() => void retryAdvisorOnly()}
                  disabled={retryingAdvisor}
                >
                  {retryingAdvisor ? (
                    <LoaderCircle className={styles.spin} size={15} />
                  ) : (
                    <RefreshCw size={15} />
                  )}
                  {retryingAdvisor ? 'Retrying Advisor' : 'Retry Advisor only'}
                </button>
              </section>
            ) : null}

            {['error', 'skipped', 'stale'].includes(
              result.steps?.debate?.status ?? '',
            ) && ['success', 'fallback'].includes(
              result.steps?.advisor?.status ?? '',
            ) ? (
              <section className={styles.debateFailure}>
                <div>
                  <Scale size={18} />
                  <span>
                    <strong>Bias review did not complete</strong>
                    <small>
                      Risk and Advisor results are already saved. Retry only the
                      Bias Review task; The Advisor profile and Risk Engine will not run again.
                    </small>
                  </span>
                </div>
                <button
                  type="button"
                  className={styles.secondaryButton}
                  onClick={() => void retryDebateOnly()}
                  disabled={retryingDebate}
                >
                  {retryingDebate ? (
                    <LoaderCircle className={styles.spin} size={15} />
                  ) : (
                    <RefreshCw size={15} />
                  )}
                  {retryingDebate ? 'Retrying bias review' : 'Retry bias review only'}
                </button>
              </section>
            ) : null}

            <nav
              aria-label="Council result sections"
              className={styles.tabs}
            >
              {tabs.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={
                    tab === item.id ? styles.activeTab : ''
                  }
                  onClick={() => setTab(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </nav>

            {tab === 'overview' ? (
              <section className={styles.overviewGrid}>
                <article
                  className={`${styles.reportCard} ${styles.advisorCard}`}
                >
                  <div className={styles.reportHeading}>
                    <span className={styles.reportIcon}>
                      <BrainCircuit size={18} />
                    </span>
                    <div>
                      <span>Hermes profile · investment-advisor</span>
                      <h2>Investment advice</h2>
                    </div>
                  </div>

                  <p className={styles.reportSummary}>
                    {result.advisor?.decision_summary ??
                      'Advisor output is unavailable.'}
                  </p>

                  <div className={styles.challengeList}>
                    {result.advisor?.recommendations
                      ?.slice(0, 3)
                      .map((item) => (
                        <div
                          key={item.recommendation_id}
                          className={styles.challengeItem}
                        >
                          <span>
                            {titleCase(item.decision)} ·{' '}
                            {titleCase(item.conviction)} conviction
                          </span>
                          <strong>
                            {item.fund_ids.join(', ')} — {item.portfolio_role}
                          </strong>
                          <p>{item.advice}</p>
                        </div>
                      ))}
                    {!result.advisor?.recommendations?.length ? (
                      <p className={styles.emptyCopy}>
                        No recommendations reported.
                      </p>
                    ) : null}
                  </div>

                  <button
                    type="button"
                    className={styles.textButton}
                    onClick={() => setTab('advisor')}
                  >
                    Read advice, evidence and scenarios
                  </button>
                </article>

                <article
                  className={`${styles.reportCard} ${styles.debateCard}`}
                >
                  <div className={styles.reportHeading}>
                    <span className={styles.reportIcon}>
                      <Scale size={18} />
                    </span>
                    <div>
                      <span>Hermes profile · anti-confirmation-bias</span>
                      <h2>Independent challenge</h2>
                    </div>
                  </div>

                  <p className={styles.reportSummary}>
                    {result.debate?.overall_verdict ??
                      'Bias-review output is unavailable.'}
                  </p>

                  <div className={styles.caseGrid}>
                    <div>
                      <span>Strongest bull case</span>
                      <p>{result.debate?.strongest_bull_case ?? '—'}</p>
                    </div>
                    <div>
                      <span>Strongest bear case</span>
                      <p>{result.debate?.strongest_bear_case ?? '—'}</p>
                    </div>
                  </div>

                  <div className={styles.reportSection}>
                    <h3>Recommendation challenges</h3>
                    <div className={styles.challengeList}>
                      {result.debate?.recommendation_challenges
                        ?.slice(0, 3)
                        .map((item) => (
                          <div
                            key={item.recommendation_id}
                            className={styles.challengeItem}
                          >
                            <span>{titleCase(item.verdict)}</span>
                            <strong>
                              {item.fund_ids.join(', ')} ·{' '}
                              {item.recommendation_id}
                            </strong>
                            <p>{item.revised_advice}</p>
                          </div>
                        ))}
                      {!result.debate?.recommendation_challenges?.length ? (
                        <p className={styles.emptyCopy}>
                          No recommendation challenges reported.
                        </p>
                      ) : null}
                    </div>
                  </div>

                  <button
                    type="button"
                    className={styles.textButton}
                    onClick={() => setTab('debate')}
                  >
                    Read complete bias review
                  </button>
                </article>
              </section>
            ) : null}

            {tab === 'advisor' ? (
              <section className={styles.fullReport}>
                <div className={styles.fullReportHeader}>
                  <span className={styles.reportIcon}>
                    <BrainCircuit size={19} />
                  </span>
                  <div>
                    <p className={styles.eyebrow}>
                      Hermes · investment-advisor
                    </p>
                    <h2>Conditional fund recommendations</h2>
                  </div>
                </div>

                <p className={styles.fullSummary}>
                  {result.advisor?.decision_summary ??
                    'Advisor output is unavailable.'}
                </p>

                <div className={styles.challengeStack}>
                  {result.advisor?.recommendations?.map((item) => (
                    <article
                      key={item.recommendation_id}
                      className={styles.challengeDetail}
                    >
                      <div className={styles.challengeHeader}>
                        <span>
                          {titleCase(item.decision)} ·{' '}
                          {titleCase(item.conviction)} conviction
                        </span>
                        <strong>
                          {item.fund_ids.join(', ')} — {item.portfolio_role}
                        </strong>
                      </div>

                      <p className={styles.reportSummary}>{item.advice}</p>

                      <div className={styles.detailGrid}>
                        <div>
                          <h3>Why this choice</h3>
                          <CompactList items={item.why_this_choice} />
                        </div>
                        <div>
                          <h3>Trade-offs</h3>
                          <CompactList items={item.tradeoffs} />
                        </div>
                        <div>
                          <h3>Evidence used</h3>
                          <CompactList
                            items={item.evidence.map(
                              (evidence) =>
                                `${evidence.fund_id}: ${evidence.metric} = ${evidence.value}. ${evidence.interpretation}`,
                            )}
                          />
                        </div>
                        <div>
                          <h3>Alternatives not preferred</h3>
                          <CompactList
                            items={item.alternatives_considered.map(
                              (alternative) =>
                                `${alternative.fund_id}: ${alternative.why_not_preferred}`,
                            )}
                            empty="No close alternative was identified."
                          />
                        </div>
                      </div>

                      <div className={styles.caseGrid}>
                        <div>
                          <span>Simple scenario</span>
                          <p>
                            {item.simple_scenario.investor_situation}{' '}
                            Goal: {item.simple_scenario.goal}. Horizon:{' '}
                            {item.simple_scenario.time_horizon}. Example:{' '}
                            {item.simple_scenario.example_amount}.{' '}
                            {item.simple_scenario.how_the_advice_applies}
                          </p>
                        </div>
                        <div>
                          <span>How this could fail</span>
                          <p>{item.simple_scenario.what_could_go_wrong}</p>
                        </div>
                      </div>

                      <div className={styles.reportSection}>
                        <h3>What would change the advice</h3>
                        <CompactList
                          items={item.conditions_that_would_change_advice}
                        />
                      </div>
                    </article>
                  ))}
                </div>

                <div className={styles.detailGrid}>
                  <div>
                    <h3>Defer or avoid until clarified</h3>
                    <CompactList
                      items={result.advisor?.defer_or_avoid?.map(
                        (item) =>
                          `${item.fund_id}: ${item.reason} Needed: ${item.fact_needed_before_reconsidering}`,
                      )}
                    />
                  </div>
                  <div>
                    <h3>Redundancy actions</h3>
                    <CompactList
                      items={result.advisor?.redundancy_actions}
                    />
                  </div>
                  <div>
                    <h3>Important missing facts</h3>
                    <CompactList
                      items={result.advisor?.important_missing_facts}
                    />
                  </div>
                  <div>
                    <h3>Limitations</h3>
                    <CompactList items={result.advisor?.limitations} />
                  </div>
                </div>
              </section>
            ) : null}

            {tab === 'debate' ? (
              <section className={styles.fullReport}>
                <div className={styles.fullReportHeader}>
                  <span className={styles.reportIcon}>
                    <Scale size={19} />
                  </span>
                  <div>
                    <p className={styles.eyebrow}>
                      Hermes · anti-confirmation-bias
                    </p>
                    <h2>Challenge to each recommendation</h2>
                  </div>
                </div>

                <p className={styles.fullSummary}>
                  {result.debate?.overall_verdict ??
                    'Bias-review output is unavailable.'}
                </p>

                <div className={styles.caseGrid}>
                  <div>
                    <span>Strongest bull case</span>
                    <p>{result.debate?.strongest_bull_case ?? '—'}</p>
                  </div>
                  <div>
                    <span>Strongest bear case</span>
                    <p>{result.debate?.strongest_bear_case ?? '—'}</p>
                  </div>
                </div>

                <div className={styles.challengeStack}>
                  {result.debate?.recommendation_challenges?.map((item) => (
                    <article
                      key={item.recommendation_id}
                      className={styles.challengeDetail}
                    >
                      <div className={styles.challengeHeader}>
                        <span>{titleCase(item.verdict)}</span>
                        <strong>
                          {item.fund_ids.join(', ')} · {item.recommendation_id}
                        </strong>
                      </div>

                      <div className={styles.detailGrid}>
                        <div>
                          <h3>What the Advisor got right</h3>
                          <CompactList
                            items={item.what_the_advisor_got_right}
                          />
                        </div>
                        <div>
                          <h3>Counterarguments</h3>
                          <CompactList items={item.counterarguments} />
                        </div>
                        <div>
                          <h3>Overlooked alternatives</h3>
                          <CompactList
                            items={item.overlooked_alternatives}
                          />
                        </div>
                        <div>
                          <h3>Evidence still needed</h3>
                          <CompactList
                            items={item.evidence_or_fact_needed}
                          />
                        </div>
                      </div>

                      <div className={styles.caseGrid}>
                        <div>
                          <span>Scenario failure case</span>
                          <p>{item.scenario_failure_case}</p>
                        </div>
                        <div>
                          <span>Revised advice</span>
                          <p>{item.revised_advice}</p>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>

                <div className={styles.detailGrid}>
                  <div>
                    <h3>Cross-cutting biases</h3>
                    <CompactList
                      items={result.debate?.cross_cutting_biases}
                    />
                  </div>
                  <div>
                    <h3>Unresolved questions</h3>
                    <CompactList
                      items={result.debate?.unresolved_questions}
                    />
                  </div>
                  <div>
                    <h3>Limitations</h3>
                    <CompactList items={result.debate?.limitations} />
                  </div>
                  <div>
                    <h3>Review confidence</h3>
                    <p className={styles.reportSummary}>
                      {result.debate
                        ? `${Math.round(result.debate.confidence * 100)}%`
                        : '—'}
                    </p>
                  </div>
                </div>
              </section>
            ) : null}

            {tab === 'risk' ? (
              <section className={styles.tableCard}>
                <div className={styles.tableHeader}>
                  <div>
                    <p className={styles.eyebrow}>
                      Deterministic output
                    </p>
                    <h2>Fund risk table</h2>
                  </div>
                  <span>
                    {result.risk_rows?.length ?? 0} reports
                  </span>
                </div>

                <div className={styles.tableScroll}>
                  <table>
                    <thead>
                      <tr>
                        <th>Fund</th>
                        <th>Risk</th>
                        <th>Quality</th>
                        <th>CAGR</th>
                        <th>Volatility</th>
                        <th>Max drawdown</th>
                        <th>Sharpe</th>
                        <th>History</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.risk_rows?.map((row) => (
                        <tr key={row.fund_id}>
                          <td>
                            <strong>{row.name}</strong>
                            <span>{row.fund_id}</span>
                          </td>
                          <td>
                            <RiskBadge row={row} />
                          </td>
                          <td>
                            {row.quality_score.toFixed(1)}
                          </td>
                          <td>{formatPercent(row.cagr)}</td>
                          <td>
                            {formatPercent(row.volatility)}
                          </td>
                          <td>
                            {formatPercent(row.max_drawdown)}
                          </td>
                          <td>
                            {formatNumber(row.sharpe)}
                          </td>
                          <td>
                            {row.history_years === null
                              ? '—'
                              : `${row.history_years.toFixed(1)}y`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}
          </>
        ) : null}
      </div>
    </main>
  );
}
