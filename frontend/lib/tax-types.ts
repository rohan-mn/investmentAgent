export type MoneyValue = string | number;

export type TaxCategory =
  | "equity_111a_112a"
  | "foreign_equity"
  | "other_stcg_slab"
  | "other_ltcg_12_5"
  | "specified_mutual_fund_slab"
  | "vda_30";

export type ResidentialStatus = "resident" | "nri" | "rnor";

export interface InstrumentInfo {
  id: string;
  name: string;
  category?: string;
  instrument_type?: "etf" | "mutual_fund" | "fund_of_fund" | "bond" | string;
  market?: "IN" | "US" | string;
  exchange?: string | null;
  native_currency?: "INR" | "USD" | string;
  provider?: string;
  symbol?: string | null;
}

export interface FundListResponse {
  count: number;
  funds: InstrumentInfo[];
}

export interface TaxpayerInput {
  tax_year: "2026-27";
  date_of_birth: string;
  residential_status: ResidentialStatus;
  has_foreign_income: boolean;
  has_foreign_assets: boolean;
  has_business_or_professional_income: boolean;
}

export interface IncomeInput {
  gross_salary: number;
  basic_salary: number;
  dearness_allowance_for_retirement_benefits: number;
  employer_nps_contribution: number;
  business_or_professional_income: number;
  interest_income: number;
  dividend_income: number;
  other_regular_income: number;
  exempt_income: number;
}

export interface ForeignIncomeInput {
  income_id: string;
  asset_name: string;
  country_code: string;
  income_type: "dividend" | "interest" | "other";
  gross_income_inr: number;
  foreign_tax_paid_inr: number;
  treaty_credit_cap_inr?: number | null;
  native_currency: string;
  conversion_note?: string | null;
  tax_disputed: boolean;
}

export interface HousePropertyInput {
  property_id: string;
  kind: "self_occupied" | "let_out";
  ownership_share: number;
  gross_annual_rent: number;
  municipal_taxes_paid: number;
  home_loan_interest: number;
}

export interface CapitalTransactionInput {
  transaction_id: string;
  fund_id?: string | null;
  asset_name: string;
  acquisition_date: string;
  sale_date: string;
  term?: "short" | "long" | null;
  tax_category: TaxCategory;
  sale_consideration: number;
  cost_of_acquisition: number;
  transfer_expenses: number;
  stt_paid: boolean;
  classification_basis?: string | null;
  country_code: string;
  native_currency: string;
  conversion_note?: string | null;
}

export interface InvestmentPositionInput {
  position_id: string;
  fund_id?: string | null;
  asset_name: string;
  acquisition_date: string;
  expected_term_on_sale?: "short" | "long" | null;
  tax_category: TaxCategory;
  amount_invested: number;
  current_value: number;
  stt_expected: boolean;
  country_code: string;
  native_currency: string;
}

export interface TaxCalculationInput {
  taxpayer: TaxpayerInput;
  income: IncomeInput;
  foreign_income: ForeignIncomeInput[];
  house_properties: HousePropertyInput[];
  capital_transactions: CapitalTransactionInput[];
  unrealised_positions: InvestmentPositionInput[];
  brought_forward_losses: {
    short_term_capital_loss: number;
    long_term_capital_loss: number;
  };
  tax_credits: {
    tds: number;
    tcs: number;
    advance_tax: number;
    self_assessment_tax: number;
    claim_estimated_foreign_tax_credit: boolean;
  };
}

export interface TaxLineItem {
  line_id: string;
  label: string;
  amount: MoneyValue;
  formula: string;
  rule_ids: string[];
}

export interface CapitalGainBreakdown {
  realised_gains_before_setoff: Record<string, MoneyValue>;
  current_year_losses: Record<string, MoneyValue>;
  losses_used: Record<string, MoneyValue>;
  taxable_gains_after_setoff: Record<string, MoneyValue>;
  losses_carried_forward: Record<string, MoneyValue>;
  equity_ltcg_exemption_used: MoneyValue;
  foreign_realised_gain: MoneyValue;
  transaction_results: Array<Record<string, unknown>>;
}

export interface ForeignTaxSummary {
  foreign_ordinary_income: MoneyValue;
  foreign_tax_paid: MoneyValue;
  estimated_indian_tax_attributable: MoneyValue;
  estimated_allowable_credit: MoneyValue;
  credit_used: MoneyValue;
  schedule_fa_required: boolean;
  schedule_fsi_required: boolean;
  schedule_tr_required: boolean;
  form_67_required: boolean;
  itr_form_hint: string;
}

export interface TaxCalculationResult {
  calculation_id: string;
  rule_pack_id: string;
  tax_year: string;
  currency: "INR";
  taxable_salary: MoneyValue;
  eligible_employer_nps_deduction: MoneyValue;
  house_property_income: MoneyValue;
  disallowed_house_property_loss: MoneyValue;
  other_regular_income: MoneyValue;
  capital_gains: CapitalGainBreakdown;
  foreign_tax: ForeignTaxSummary;
  regular_taxable_income: MoneyValue;
  special_rate_taxable_income: MoneyValue;
  total_income: MoneyValue;
  slab_tax_before_rebate: MoneyValue;
  resident_rebate: MoneyValue;
  resident_rebate_marginal_relief: MoneyValue;
  special_rate_tax: MoneyValue;
  tax_before_surcharge_and_cess: MoneyValue;
  surcharge: MoneyValue;
  cess: MoneyValue;
  total_tax_liability: MoneyValue;
  tax_credits: MoneyValue;
  net_tax_payable: MoneyValue;
  refund_due: MoneyValue;
  line_items: TaxLineItem[];
  warnings: string[];
  professional_review_required: boolean;
  rule_source_ids: string[];
}

export type RiskLevel = "no_risk" | "low_risk" | "medium_risk" | "high_risk";
export type StrategyClass = "tax_saving" | "tax_efficiency" | "compliance" | "wealth_scenario" | "research_only";

export interface PlanningOpportunity {
  opportunity_id: string;
  opportunity_type: string;
  title: string;
  action: string;
  risk_level: RiskLevel;
  risk_summary: string;
  strategy_class: StrategyClass;
  default_stance: "execute" | "consider" | "avoid" | "review";
  current_year_tax_delta: MoneyValue;
  estimated_future_tax_delta: MoneyValue;
  estimated_future_tax_cost: MoneyValue;
  amount_required_or_reallocated: MoneyValue;
  calculations: string[];
  assumptions: string[];
  caveats: string[];
  rule_ids: string[];
  professional_review_required: boolean;
}

export interface AgentRecommendation {
  opportunity_id: string;
  priority: "high" | "medium" | "low";
  stance: "execute" | "consider" | "avoid" | "review";
  action: string;
  rationale: string;
  mathematical_evidence: string[];
  caveats: string[];
}

export interface AgentPlanStep {
  sequence: number;
  opportunity_id: string;
  timeframe: string;
  action: string;
  success_check: string;
  caveats: string[];
}

export interface TaxAgentAdvice {
  calculation_id: string;
  instruction_response: string;
  instruction_conflicts: string[];
  summary: string;
  recommendations: AgentRecommendation[];
  plan: AgentPlanStep[];
  warnings: string[];
  professional_review_topics: string[];
  disclaimer: string;
}

export interface DeterministicAnalysis {
  calculation: TaxCalculationResult;
  opportunities: PlanningOpportunity[];
}

export interface AdviceEnvelope extends DeterministicAnalysis {
  advice: TaxAgentAdvice;
}
