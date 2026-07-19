export type BudgetProvider = {
  used: number;
  budget: number;
  remaining: number;
  input_estimated_tokens: number;
  output_tokens: number;
};

export type BudgetStatus = {
  date: string;
  timezone: string;
  providers: Record<string, BudgetProvider>;
  policy: string;
};

export type CouncilHealth = {
  status: string;
  backend: string;
  analysis_currency: string;
  orchestration_runtime: string;
  kanban_board: string;
  advisor_profile: string;
  debate_profile: string;
};

export type RiskRow = {
  fund_id: string;
  name: string;
  category: string;
  risk_score: number;
  risk_level: string;
  quality_score: number;
  cagr: number | null;
  volatility: number | null;
  max_drawdown: number | null;
  sharpe: number | null;
  history_years: number | null;
};

export type MetricEvidence = {
  fund_id: string;
  metric: string;
  value: string;
  interpretation: string;
};

export type SimpleScenario = {
  investor_situation: string;
  goal: string;
  time_horizon: string;
  example_amount: string;
  how_the_advice_applies: string;
  what_could_go_wrong: string;
};

export type AlternativeConsidered = {
  fund_id: string;
  why_not_preferred: string;
};

export type FundRecommendation = {
  recommendation_id: string;
  fund_ids: string[];
  decision: string;
  portfolio_role: string;
  conviction: string;
  advice: string;
  why_this_choice: string[];
  evidence: MetricEvidence[];
  tradeoffs: string[];
  alternatives_considered: AlternativeConsidered[];
  simple_scenario: SimpleScenario;
  conditions_that_would_change_advice: string[];
};

export type DeferredFund = {
  fund_id: string;
  reason: string;
  fact_needed_before_reconsidering: string;
};

export type AdvisorReport = {
  decision_summary: string;
  recommendations: FundRecommendation[];
  defer_or_avoid: DeferredFund[];
  redundancy_actions: string[];
  important_missing_facts: string[];
  principles_applied: string[];
  limitations: string[];
  not_personalized: boolean;
  _generation?: Record<string, unknown>;
};

export type RecommendationChallenge = {
  recommendation_id: string;
  fund_ids: string[];
  verdict: string;
  what_the_advisor_got_right: string[];
  counterarguments: string[];
  overlooked_alternatives: string[];
  scenario_failure_case: string;
  evidence_or_fact_needed: string[];
  revised_advice: string;
};

export type DebateReport = {
  overall_verdict: string;
  recommendation_challenges: RecommendationChallenge[];
  strongest_bear_case: string;
  strongest_bull_case: string;
  cross_cutting_biases: string[];
  unresolved_questions: string[];
  confidence: number;
  limitations: string[];
  not_personalized: boolean;
  _generation?: Record<string, unknown>;
};

export type CouncilResult = {
  workflow_run_id: string;
  started_at: string;
  finished_at?: string;
  status: 'success' | 'partial';
  force_llm_refresh: boolean;
  orchestration?: {
    runtime: string;
    board: string;
    advisor_profile: string;
    debate_profile: string;
  };
  steps: Record<
    string,
    {
      status: string;
      cached?: boolean;
      reason?: string;
      runtime?: string;
      profile?: string;
      board?: string;
      task_id?: string;
    }
  >;
  errors: string[];
  advisor?: AdvisorReport;
  debate?: DebateReport;
  risk_rows: RiskRow[];
  budget: BudgetStatus;
};
