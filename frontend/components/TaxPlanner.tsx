"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  BriefcaseBusiness,
  Calculator,
  CheckCircle2,
  ChevronRight,
  CircleDollarSign,
  Globe2,
  Home,
  Landmark,
  Loader2,
  Plus,
  ReceiptText,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  WalletCards,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ComponentType, ReactNode } from "react";

import { analyseTaxStrategies, fetchRegistryFunds, requestTaxAdvice } from "../lib/tax-api";
import type {
  AdviceEnvelope,
  CapitalTransactionInput,
  DeterministicAnalysis,
  ForeignIncomeInput,
  HousePropertyInput,
  InstrumentInfo,
  InvestmentPositionInput,
  PlanningOpportunity,
  TaxAgentAdvice,
  TaxCalculationInput,
  TaxCategory,
} from "../lib/tax-types";
import styles from "./TaxPlanner.module.css";

const steps = [
  { label: "Income", icon: BriefcaseBusiness },
  { label: "Holdings", icon: WalletCards },
  { label: "Sales & foreign", icon: Globe2 },
  { label: "Property & credits", icon: Home },
  { label: "Review", icon: ReceiptText },
];

const categoryLabels: Record<TaxCategory, string> = {
  equity_111a_112a: "Indian STT-paid equity / equity-oriented fund",
  foreign_equity: "Foreign shares or foreign-listed ETF",
  other_stcg_slab: "Other asset: short-term at slab rate",
  other_ltcg_12_5: "Other asset: long-term at 12.5%",
  specified_mutual_fund_slab: "Specified mutual fund: slab-rate treatment",
  vda_30: "Virtual digital asset: 30%",
};

const emptyInput: TaxCalculationInput = {
  taxpayer: {
    tax_year: "2026-27",
    date_of_birth: "1990-01-01",
    residential_status: "resident",
    has_foreign_income: false,
    has_foreign_assets: false,
    has_business_or_professional_income: false,
  },
  income: {
    gross_salary: 0,
    basic_salary: 0,
    dearness_allowance_for_retirement_benefits: 0,
    employer_nps_contribution: 0,
    business_or_professional_income: 0,
    interest_income: 0,
    dividend_income: 0,
    other_regular_income: 0,
    exempt_income: 0,
  },
  foreign_income: [],
  house_properties: [],
  capital_transactions: [],
  unrealised_positions: [],
  brought_forward_losses: {
    short_term_capital_loss: 0,
    long_term_capital_loss: 0,
  },
  tax_credits: {
    tds: 0,
    tcs: 0,
    advance_tax: 0,
    self_assessment_tax: 0,
    claim_estimated_foreign_tax_credit: false,
  },
};

type HoldingDraft = Omit<InvestmentPositionInput, "position_id" | "tax_category"> & {
  tax_category: TaxCategory | "";
};

type SaleDraft = Omit<CapitalTransactionInput, "transaction_id" | "tax_category"> & {
  tax_category: TaxCategory | "";
};

const todayIso = new Date().toISOString().slice(0, 10);

const emptyHolding = (): HoldingDraft => ({
  fund_id: null,
  asset_name: "",
  acquisition_date: "2025-04-01",
  expected_term_on_sale: null,
  tax_category: "",
  amount_invested: 0,
  current_value: 0,
  stt_expected: false,
  country_code: "IN",
  native_currency: "INR",
});

const emptySale = (): SaleDraft => ({
  fund_id: null,
  asset_name: "",
  acquisition_date: "2025-04-01",
  sale_date: todayIso,
  term: null,
  tax_category: "",
  sale_consideration: 0,
  cost_of_acquisition: 0,
  transfer_expenses: 0,
  stt_paid: false,
  classification_basis: "User-reviewed tax classification in Tax Planner UI",
  country_code: "IN",
  native_currency: "INR",
  conversion_note: null,
});

const emptyForeignIncome = (): ForeignIncomeInput => ({
  income_id: "",
  asset_name: "",
  country_code: "US",
  income_type: "dividend",
  gross_income_inr: 0,
  foreign_tax_paid_inr: 0,
  treaty_credit_cap_inr: null,
  native_currency: "USD",
  conversion_note: "",
  tax_disputed: false,
});

const emptyProperty = (): HousePropertyInput => ({
  property_id: "",
  kind: "self_occupied",
  ownership_share: 1,
  gross_annual_rent: 0,
  municipal_taxes_paid: 0,
  home_loan_interest: 0,
});

function id(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function numberValue(value: string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function moneyNumber(value: string | number | undefined): number {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function inr(value: string | number | undefined, compact = false): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: compact ? 0 : 2,
    notation: compact ? "compact" : "standard",
  }).format(moneyNumber(value));
}

function inferredFundBase(fund: InstrumentInfo) {
  const isForeign = fund.market === "US" || fund.native_currency === "USD";
  return {
    fund_id: fund.id,
    asset_name: fund.name,
    country_code: isForeign ? "US" : "IN",
    native_currency: fund.native_currency ?? (isForeign ? "USD" : "INR"),
    tax_category: (isForeign ? "foreign_equity" : "") as TaxCategory | "",
  };
}

function inferredHoldingFundFields(fund: InstrumentInfo): Partial<HoldingDraft> {
  return {
    ...inferredFundBase(fund),
    stt_expected: false,
  };
}

function inferredSaleFundFields(fund: InstrumentInfo): Partial<SaleDraft> {
  return {
    ...inferredFundBase(fund),
    stt_paid: false,
  };
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className={styles.field}>
      <span className={styles.fieldLabel}>{label}</span>
      {children}
      {hint ? <span className={styles.fieldHint}>{hint}</span> : null}
    </label>
  );
}

function MoneyInput({
  value,
  onChange,
  placeholder,
}: {
  value: number;
  onChange: (value: number) => void;
  placeholder?: string;
}) {
  return (
    <div className={styles.moneyInput}>
      <span>₹</span>
      <input
        type="number"
        min="0"
        step="0.01"
        value={value || ""}
        placeholder={placeholder ?? "0"}
        onChange={(event) => onChange(numberValue(event.target.value))}
      />
    </div>
  );
}

function SectionHeading({
  icon: Icon,
  title,
  description,
}: {
  icon: ComponentType<{ size?: number }>;
  title: string;
  description: string;
}) {
  return (
    <div className={styles.sectionHeading}>
      <div className={styles.sectionIcon}><Icon size={20} /></div>
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

function EmptyState({ children }: { children: ReactNode }) {
  return <div className={styles.emptyState}>{children}</div>;
}

export default function TaxPlanner() {
  const [activeStep, setActiveStep] = useState(0);
  const [taxInput, setTaxInput] = useState<TaxCalculationInput>(emptyInput);
  const [funds, setFunds] = useState<InstrumentInfo[]>([]);
  const [registryQuery, setRegistryQuery] = useState("");
  const [registryError, setRegistryError] = useState<string | null>(null);
  const [holdingDraft, setHoldingDraft] = useState<HoldingDraft>(emptyHolding());
  const [saleDraft, setSaleDraft] = useState<SaleDraft>(emptySale());
  const [foreignDraft, setForeignDraft] = useState<ForeignIncomeInput>(emptyForeignIncome());
  const [propertyDraft, setPropertyDraft] = useState<HousePropertyInput>(emptyProperty());
  const [analysis, setAnalysis] = useState<DeterministicAnalysis | null>(null);
  const [advice, setAdvice] = useState<TaxAgentAdvice | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isCalculating, setIsCalculating] = useState(false);
  const [userInstructions, setUserInstructions] = useState(
    "Give me both tax-saving advice and a step-by-step plan. Prioritise lawful savings, preserve emergency liquidity, and avoid unnecessary debt.",
  );

  useEffect(() => {
    let cancelled = false;
    fetchRegistryFunds()
      .then((response) => {
        if (!cancelled) setFunds(response.funds ?? []);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setRegistryError(
            error instanceof Error
              ? error.message
              : "Could not load the investment registry.",
          );
        }
      });
    return () => { cancelled = true; };
  }, []);

  const visibleFunds = useMemo(() => {
    const query = registryQuery.trim().toLowerCase();
    if (!query) return funds.slice(0, 12);
    return funds
      .filter((fund) =>
        [fund.name, fund.id, fund.category, fund.symbol, fund.market]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(query)),
      )
      .slice(0, 20);
  }, [funds, registryQuery]);

  const selectedHoldingFund = useMemo(
    () => funds.find((fund) => fund.id === holdingDraft.fund_id),
    [funds, holdingDraft.fund_id],
  );
  const selectedSaleFund = useMemo(
    () => funds.find((fund) => fund.id === saleDraft.fund_id),
    [funds, saleDraft.fund_id],
  );

  function markForeign(countryCode: string, hasIncome = false) {
    if (countryCode === "IN") return;
    setTaxInput((current) => ({
      ...current,
      taxpayer: {
        ...current.taxpayer,
        has_foreign_assets: true,
        has_foreign_income: current.taxpayer.has_foreign_income || hasIncome,
      },
    }));
  }

  function selectHoldingFund(fund: InstrumentInfo) {
    const inferred = inferredHoldingFundFields(fund);
    setHoldingDraft((current) => ({ ...current, ...inferred }));
    setRegistryQuery(fund.name);
  }

  function selectSaleFund(fund: InstrumentInfo) {
    const inferred = inferredSaleFundFields(fund);
    setSaleDraft((current) => ({ ...current, ...inferred }));
    setRegistryQuery(fund.name);
  }

  function addHolding() {
    setFormError(null);
    if (!holdingDraft.asset_name.trim()) {
      setFormError("Select a registry fund or enter an asset name.");
      return;
    }
    if (!holdingDraft.tax_category) {
      setFormError("Review and select the holding's Indian tax classification.");
      return;
    }
    if (holdingDraft.amount_invested <= 0 || holdingDraft.current_value < 0) {
      setFormError("Enter a positive invested amount and a valid current value.");
      return;
    }
    const position: InvestmentPositionInput = {
      position_id: id("position"),
      fund_id: holdingDraft.fund_id ?? null,
      asset_name: holdingDraft.asset_name.trim(),
      acquisition_date: holdingDraft.acquisition_date,
      expected_term_on_sale: holdingDraft.expected_term_on_sale ?? null,
      tax_category: holdingDraft.tax_category,
      amount_invested: holdingDraft.amount_invested,
      current_value: holdingDraft.current_value,
      stt_expected: holdingDraft.stt_expected,
      country_code: holdingDraft.country_code.toUpperCase(),
      native_currency: holdingDraft.native_currency.toUpperCase(),
    };
    setTaxInput((current) => ({
      ...current,
      unrealised_positions: [...current.unrealised_positions, position],
      taxpayer: {
        ...current.taxpayer,
        has_foreign_assets:
          current.taxpayer.has_foreign_assets || position.country_code !== "IN",
      },
    }));
    setHoldingDraft(emptyHolding());
    setRegistryQuery("");
  }

  function addSale() {
    setFormError(null);
    if (!saleDraft.asset_name.trim()) {
      setFormError("Select a registry fund or enter the sold asset name.");
      return;
    }
    if (!saleDraft.tax_category) {
      setFormError("Select the sale's tax classification.");
      return;
    }
    if (saleDraft.sale_date <= saleDraft.acquisition_date) {
      setFormError("Sale date must be after acquisition date.");
      return;
    }
    if (saleDraft.cost_of_acquisition < 0 || saleDraft.sale_consideration < 0) {
      setFormError("Cost and sale consideration cannot be negative.");
      return;
    }
    if (saleDraft.tax_category === "equity_111a_112a" && !saleDraft.stt_paid) {
      setFormError("Indian 111A/112A classification requires STT paid.");
      return;
    }
    if (saleDraft.tax_category === "foreign_equity" && saleDraft.country_code === "IN") {
      setFormError("Foreign equity requires a non-Indian country code.");
      return;
    }
    const transaction: CapitalTransactionInput = {
      transaction_id: id("sale"),
      fund_id: saleDraft.fund_id ?? null,
      asset_name: saleDraft.asset_name.trim(),
      acquisition_date: saleDraft.acquisition_date,
      sale_date: saleDraft.sale_date,
      term: saleDraft.term ?? null,
      tax_category: saleDraft.tax_category,
      sale_consideration: saleDraft.sale_consideration,
      cost_of_acquisition: saleDraft.cost_of_acquisition,
      transfer_expenses: saleDraft.transfer_expenses,
      stt_paid: saleDraft.stt_paid,
      classification_basis: saleDraft.classification_basis,
      country_code: saleDraft.country_code.toUpperCase(),
      native_currency: saleDraft.native_currency.toUpperCase(),
      conversion_note:
        saleDraft.country_code === "IN"
          ? null
          : saleDraft.conversion_note || "INR amounts entered by the user; verify SBI TT buying-rate evidence.",
    };
    setTaxInput((current) => ({
      ...current,
      capital_transactions: [...current.capital_transactions, transaction],
      taxpayer: {
        ...current.taxpayer,
        has_foreign_assets:
          current.taxpayer.has_foreign_assets || transaction.country_code !== "IN",
        has_foreign_income:
          current.taxpayer.has_foreign_income || transaction.country_code !== "IN",
      },
    }));
    setSaleDraft(emptySale());
    setRegistryQuery("");
  }

  function addForeignIncome() {
    setFormError(null);
    if (!foreignDraft.asset_name.trim() || foreignDraft.gross_income_inr <= 0) {
      setFormError("Enter the foreign income source and gross INR amount.");
      return;
    }
    const item: ForeignIncomeInput = {
      ...foreignDraft,
      income_id: id("foreign-income"),
      country_code: foreignDraft.country_code.toUpperCase(),
      native_currency: foreignDraft.native_currency.toUpperCase(),
      conversion_note:
        foreignDraft.conversion_note ||
        "INR amount entered by the user; verify the applicable SBI TT buying-rate evidence.",
    };
    setTaxInput((current) => ({
      ...current,
      foreign_income: [...current.foreign_income, item],
      taxpayer: {
        ...current.taxpayer,
        has_foreign_income: true,
        has_foreign_assets: true,
      },
    }));
    setForeignDraft(emptyForeignIncome());
  }

  function addProperty() {
    setFormError(null);
    const property: HousePropertyInput = {
      ...propertyDraft,
      property_id: propertyDraft.property_id.trim() || id("property"),
    };
    setTaxInput((current) => ({
      ...current,
      house_properties: [...current.house_properties, property],
    }));
    setPropertyDraft(emptyProperty());
  }

  async function calculate() {
    setFormError(null);
    setAgentError(null);
    setAdvice(null);
    setIsCalculating(true);
    try {
      const deterministic = await analyseTaxStrategies(taxInput, userInstructions);
      setAnalysis(deterministic);
      try {
        const complete: AdviceEnvelope = await requestTaxAdvice(taxInput, userInstructions);
        setAnalysis({ calculation: complete.calculation, opportunities: complete.opportunities });
        setAdvice(complete.advice);
      } catch (error: unknown) {
        setAgentError(
          error instanceof Error
            ? error.message
            : "Hermes advice was unavailable. Deterministic results are still shown.",
        );
      }
    } catch (error: unknown) {
      setAnalysis(null);
      setFormError(error instanceof Error ? error.message : "Tax calculation failed.");
    } finally {
      setIsCalculating(false);
    }
  }

  const totalUnrealised = taxInput.unrealised_positions.reduce(
    (sum, position) => sum + position.current_value - position.amount_invested,
    0,
  );
  const totalRealised = taxInput.capital_transactions.reduce(
    (sum, transaction) =>
      sum + transaction.sale_consideration - transaction.cost_of_acquisition - transaction.transfer_expenses,
    0,
  );

  return (
    <main className={styles.page}>
      <div className={styles.ambientOne} />
      <div className={styles.ambientTwo} />
      <header className={styles.topbar}>
        <Link href="/" className={styles.backLink}><ArrowLeft size={16} /> Portfolio dashboard</Link>
        <div className={styles.engineBadge}><ShieldCheck size={15} /> Deterministic engine + Hermes</div>
      </header>

      <section className={styles.hero}>
        <div>
          <span className={styles.eyebrow}>India · New regime · Tax Year 2026–27</span>
          <h1>Tax Planner</h1>
          <p>
            Enter income, current investments, taxable sales, foreign income, property and paid taxes.
            Python calculates the liability; Hermes explains only validated opportunities.
          </p>
        </div>
        <div className={styles.heroMetric}>
          <CircleDollarSign size={24} />
          <div>
            <span>Current model</span>
            <strong>{analysis ? inr(analysis.calculation.net_tax_payable, true) : "Not calculated"}</strong>
          </div>
        </div>
      </section>

      <nav className={styles.steps} aria-label="Tax planner steps">
        {steps.map((step, index) => {
          const Icon = step.icon;
          return (
            <button
              type="button"
              key={step.label}
              className={`${styles.step} ${index === activeStep ? styles.stepActive : ""}`}
              onClick={() => setActiveStep(index)}
            >
              <span>{index < activeStep ? <CheckCircle2 size={18} /> : <Icon size={18} />}</span>
              <small>0{index + 1}</small>
              <strong>{step.label}</strong>
            </button>
          );
        })}
      </nav>

      {formError ? <div className={styles.errorBanner}><AlertTriangle size={18} /> {formError}</div> : null}

      <section className={styles.workspace}>
        <div className={styles.formPanel}>
          {activeStep === 0 ? (
            <div className={styles.stepContent}>
              <SectionHeading
                icon={BriefcaseBusiness}
                title="Taxpayer and income"
                description="Annual amounts for Tax Year 2026–27. Enter foreign dividends separately later to avoid double counting."
              />
              <div className={styles.gridThree}>
                <Field label="Date of birth">
                  <input
                    type="date"
                    value={taxInput.taxpayer.date_of_birth}
                    onChange={(event) => setTaxInput((current) => ({
                      ...current,
                      taxpayer: { ...current.taxpayer, date_of_birth: event.target.value },
                    }))}
                  />
                </Field>
                <Field label="Residential status" hint="Foreign schedules are generated only for residents.">
                  <select
                    value={taxInput.taxpayer.residential_status}
                    onChange={(event) => setTaxInput((current) => ({
                      ...current,
                      taxpayer: {
                        ...current.taxpayer,
                        residential_status: event.target.value as TaxCalculationInput["taxpayer"]["residential_status"],
                      },
                    }))}
                  >
                    <option value="resident">Resident</option>
                    <option value="rnor">Resident but not ordinarily resident</option>
                    <option value="nri">Non-resident</option>
                  </select>
                </Field>
                <Field label="Tax year">
                  <input value="2026–27" disabled />
                </Field>
              </div>

              <div className={styles.subsection}>
                <h3>Salary and employer NPS</h3>
                <div className={styles.gridThree}>
                  <Field label="Gross salary"><MoneyInput value={taxInput.income.gross_salary} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, gross_salary: value } }))} /></Field>
                  <Field label="Basic salary"><MoneyInput value={taxInput.income.basic_salary} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, basic_salary: value } }))} /></Field>
                  <Field label="DA eligible for retirement benefits"><MoneyInput value={taxInput.income.dearness_allowance_for_retirement_benefits} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, dearness_allowance_for_retirement_benefits: value } }))} /></Field>
                  <Field label="Employer NPS contribution" hint="The engine tests the eligible 14% cap."><MoneyInput value={taxInput.income.employer_nps_contribution} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, employer_nps_contribution: value } }))} /></Field>
                </div>
              </div>

              <div className={styles.subsection}>
                <h3>Other Indian income</h3>
                <div className={styles.gridThree}>
                  <Field label="Business / professional income"><MoneyInput value={taxInput.income.business_or_professional_income} onChange={(value) => setTaxInput((c) => ({
                    ...c,
                    income: { ...c.income, business_or_professional_income: value },
                    taxpayer: { ...c.taxpayer, has_business_or_professional_income: value > 0 },
                  }))} /></Field>
                  <Field label="Indian interest income"><MoneyInput value={taxInput.income.interest_income} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, interest_income: value } }))} /></Field>
                  <Field label="Indian dividend income"><MoneyInput value={taxInput.income.dividend_income} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, dividend_income: value } }))} /></Field>
                  <Field label="Other regular income"><MoneyInput value={taxInput.income.other_regular_income} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, other_regular_income: value } }))} /></Field>
                  <Field label="Exempt income (reporting only)"><MoneyInput value={taxInput.income.exempt_income} onChange={(value) => setTaxInput((c) => ({ ...c, income: { ...c.income, exempt_income: value } }))} /></Field>
                </div>
              </div>
            </div>
          ) : null}

          {activeStep === 1 ? (
            <div className={styles.stepContent}>
              <SectionHeading
                icon={WalletCards}
                title="Current holdings"
                description="These positions are unrealised. Appreciation is shown for planning but is not treated as a current taxable sale."
              />

              <div className={styles.registryBox}>
                <div className={styles.searchInput}><Search size={17} /><input value={registryQuery} onChange={(event) => setRegistryQuery(event.target.value)} placeholder="Search the fund registry by name, ID or symbol" /></div>
                {registryError ? <p className={styles.inlineWarning}>Registry unavailable: {registryError}. Manual assets still work.</p> : null}
                {registryQuery && !selectedHoldingFund ? (
                  <div className={styles.fundResults}>
                    {visibleFunds.map((fund) => (
                      <button type="button" key={fund.id} onClick={() => selectHoldingFund(fund)}>
                        <span><strong>{fund.name}</strong><small>{fund.id} · {fund.market ?? "—"} · {fund.instrument_type ?? "instrument"}</small></span>
                        <ChevronRight size={16} />
                      </button>
                    ))}
                    {!visibleFunds.length ? <span className={styles.noResult}>No registry match. Enter a manual asset below.</span> : null}
                  </div>
                ) : null}
              </div>

              <div className={styles.gridThree}>
                <Field label="Asset / fund name"><input value={holdingDraft.asset_name} onChange={(event) => setHoldingDraft((current) => ({ ...current, fund_id: null, asset_name: event.target.value }))} placeholder="Registry selection or manual name" /></Field>
                <Field label="Acquisition date"><input type="date" value={holdingDraft.acquisition_date} onChange={(event) => setHoldingDraft((current) => ({ ...current, acquisition_date: event.target.value }))} /></Field>
                <Field label="Tax classification" hint={holdingDraft.country_code === "IN" ? "Indian fund classifications must be reviewed; market alone is insufficient." : "Foreign shares use the 24-month holding-period path."}>
                  <select value={holdingDraft.tax_category} onChange={(event) => setHoldingDraft((current) => ({ ...current, tax_category: event.target.value as TaxCategory | "" }))}>
                    <option value="">Select classification</option>
                    {Object.entries(categoryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </Field>
                <Field label="Amount invested"><MoneyInput value={holdingDraft.amount_invested} onChange={(value) => setHoldingDraft((current) => ({ ...current, amount_invested: value }))} /></Field>
                <Field label="Current value"><MoneyInput value={holdingDraft.current_value} onChange={(value) => setHoldingDraft((current) => ({ ...current, current_value: value }))} /></Field>
                <Field label="Country code"><input maxLength={2} value={holdingDraft.country_code} onChange={(event) => {
                  const country = event.target.value.toUpperCase();
                  setHoldingDraft((current) => ({ ...current, country_code: country }));
                  markForeign(country);
                }} /></Field>
                <Field label="Native currency"><input maxLength={3} value={holdingDraft.native_currency} onChange={(event) => setHoldingDraft((current) => ({ ...current, native_currency: event.target.value.toUpperCase() }))} /></Field>
                <Field label="Expected sale treatment" hint="Optional; the engine can derive term from dates for Indian and foreign equity.">
                  <select value={holdingDraft.expected_term_on_sale ?? ""} onChange={(event) => setHoldingDraft((current) => ({ ...current, expected_term_on_sale: (event.target.value || null) as "short" | "long" | null }))}>
                    <option value="">Derive from date</option><option value="short">Short term</option><option value="long">Long term</option>
                  </select>
                </Field>
                <label className={styles.checkboxField}><input type="checkbox" checked={holdingDraft.stt_expected} onChange={(event) => setHoldingDraft((current) => ({ ...current, stt_expected: event.target.checked }))} /><span>STT expected on sale</span></label>
              </div>
              <button type="button" className={styles.secondaryButton} onClick={addHolding}><Plus size={17} /> Add holding</button>

              <div className={styles.itemList}>
                {taxInput.unrealised_positions.length ? taxInput.unrealised_positions.map((position) => {
                  const gain = position.current_value - position.amount_invested;
                  return (
                    <article key={position.position_id} className={styles.itemCard}>
                      <div><strong>{position.asset_name}</strong><span>{categoryLabels[position.tax_category]} · {position.country_code}</span></div>
                      <div className={gain >= 0 ? styles.positive : styles.negative}>{gain >= 0 ? "+" : ""}{inr(gain)}</div>
                      <button type="button" aria-label="Remove holding" onClick={() => setTaxInput((current) => ({ ...current, unrealised_positions: current.unrealised_positions.filter((item) => item.position_id !== position.position_id) }))}><Trash2 size={16} /></button>
                    </article>
                  );
                }) : <EmptyState>No current holdings added. Registry selection is optional; manual assets are supported.</EmptyState>}
              </div>
            </div>
          ) : null}

          {activeStep === 2 ? (
            <div className={styles.stepContent}>
              <SectionHeading
                icon={Globe2}
                title="Realised sales and foreign income"
                description="Only realised sales enter current capital-gains tax. US and other foreign shares follow a different classification from Indian STT-paid equity."
              />

              <div className={styles.subsection}>
                <h3>Sold investments</h3>
                <div className={styles.registryBox}>
                  <div className={styles.searchInput}><Search size={17} /><input value={registryQuery} onChange={(event) => setRegistryQuery(event.target.value)} placeholder="Search registry for the sold fund or stock" /></div>
                  {registryQuery && !selectedSaleFund ? <div className={styles.fundResults}>{visibleFunds.map((fund) => <button type="button" key={fund.id} onClick={() => selectSaleFund(fund)}><span><strong>{fund.name}</strong><small>{fund.id} · {fund.market ?? "—"}</small></span><ChevronRight size={16} /></button>)}</div> : null}
                </div>
                <div className={styles.gridThree}>
                  <Field label="Asset / fund name"><input value={saleDraft.asset_name} onChange={(event) => setSaleDraft((current) => ({ ...current, fund_id: null, asset_name: event.target.value }))} /></Field>
                  <Field label="Acquisition date"><input type="date" value={saleDraft.acquisition_date} onChange={(event) => setSaleDraft((current) => ({ ...current, acquisition_date: event.target.value }))} /></Field>
                  <Field label="Sale date"><input type="date" value={saleDraft.sale_date} onChange={(event) => setSaleDraft((current) => ({ ...current, sale_date: event.target.value }))} /></Field>
                  <Field label="Cost of acquisition"><MoneyInput value={saleDraft.cost_of_acquisition} onChange={(value) => setSaleDraft((current) => ({ ...current, cost_of_acquisition: value }))} /></Field>
                  <Field label="Sale consideration"><MoneyInput value={saleDraft.sale_consideration} onChange={(value) => setSaleDraft((current) => ({ ...current, sale_consideration: value }))} /></Field>
                  <Field label="Transfer expenses"><MoneyInput value={saleDraft.transfer_expenses} onChange={(value) => setSaleDraft((current) => ({ ...current, transfer_expenses: value }))} /></Field>
                  <Field label="Tax classification"><select value={saleDraft.tax_category} onChange={(event) => setSaleDraft((current) => ({ ...current, tax_category: event.target.value as TaxCategory | "" }))}><option value="">Select classification</option>{Object.entries(categoryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field>
                  <Field label="Country code"><input maxLength={2} value={saleDraft.country_code} onChange={(event) => {
                    const country = event.target.value.toUpperCase();
                    setSaleDraft((current) => ({ ...current, country_code: country }));
                    markForeign(country, true);
                  }} /></Field>
                  <Field label="Native currency"><input maxLength={3} value={saleDraft.native_currency} onChange={(event) => setSaleDraft((current) => ({ ...current, native_currency: event.target.value.toUpperCase() }))} /></Field>
                  <Field label="INR conversion evidence" hint="Required for foreign transactions; preserve the applicable SBI TT buying-rate record."><input value={saleDraft.conversion_note ?? ""} onChange={(event) => setSaleDraft((current) => ({ ...current, conversion_note: event.target.value }))} placeholder="Rate/date/source used" /></Field>
                  <label className={styles.checkboxField}><input type="checkbox" checked={saleDraft.stt_paid} onChange={(event) => setSaleDraft((current) => ({ ...current, stt_paid: event.target.checked }))} /><span>STT paid</span></label>
                </div>
                <button type="button" className={styles.secondaryButton} onClick={addSale}><Plus size={17} /> Add realised sale</button>
                <div className={styles.itemList}>
                  {taxInput.capital_transactions.map((transaction) => {
                    const gain = transaction.sale_consideration - transaction.cost_of_acquisition - transaction.transfer_expenses;
                    return <article key={transaction.transaction_id} className={styles.itemCard}><div><strong>{transaction.asset_name}</strong><span>{transaction.acquisition_date} → {transaction.sale_date} · {transaction.country_code}</span></div><div className={gain >= 0 ? styles.positive : styles.negative}>{gain >= 0 ? "+" : ""}{inr(gain)}</div><button type="button" onClick={() => setTaxInput((current) => ({ ...current, capital_transactions: current.capital_transactions.filter((item) => item.transaction_id !== transaction.transaction_id) }))}><Trash2 size={16} /></button></article>;
                  })}
                  {!taxInput.capital_transactions.length ? <EmptyState>No realised sales added.</EmptyState> : null}
                </div>
              </div>

              <div className={styles.subsection}>
                <h3>Foreign dividends, interest or other income</h3>
                <p className={styles.subtext}>Enter gross income and foreign withholding in INR. Do not repeat these amounts in the Indian dividend/interest fields.</p>
                <div className={styles.gridThree}>
                  <Field label="Source / asset"><input value={foreignDraft.asset_name} onChange={(event) => setForeignDraft((current) => ({ ...current, asset_name: event.target.value }))} placeholder="Example: US brokerage dividends" /></Field>
                  <Field label="Income type"><select value={foreignDraft.income_type} onChange={(event) => setForeignDraft((current) => ({ ...current, income_type: event.target.value as ForeignIncomeInput["income_type"] }))}><option value="dividend">Dividend</option><option value="interest">Interest</option><option value="other">Other</option></select></Field>
                  <Field label="Country code"><input maxLength={2} value={foreignDraft.country_code} onChange={(event) => setForeignDraft((current) => ({ ...current, country_code: event.target.value.toUpperCase() }))} /></Field>
                  <Field label="Gross income in INR"><MoneyInput value={foreignDraft.gross_income_inr} onChange={(value) => setForeignDraft((current) => ({ ...current, gross_income_inr: value }))} /></Field>
                  <Field label="Foreign tax withheld in INR"><MoneyInput value={foreignDraft.foreign_tax_paid_inr} onChange={(value) => setForeignDraft((current) => ({ ...current, foreign_tax_paid_inr: value }))} /></Field>
                  <Field label="Treaty credit cap in INR" hint="Optional item-level ceiling."><MoneyInput value={foreignDraft.treaty_credit_cap_inr ?? 0} onChange={(value) => setForeignDraft((current) => ({ ...current, treaty_credit_cap_inr: value || null }))} /></Field>
                  <Field label="Native currency"><input maxLength={3} value={foreignDraft.native_currency} onChange={(event) => setForeignDraft((current) => ({ ...current, native_currency: event.target.value.toUpperCase() }))} /></Field>
                  <Field label="INR conversion evidence"><input value={foreignDraft.conversion_note ?? ""} onChange={(event) => setForeignDraft((current) => ({ ...current, conversion_note: event.target.value }))} placeholder="Rate/date/source used" /></Field>
                  <label className={styles.checkboxField}><input type="checkbox" checked={foreignDraft.tax_disputed} onChange={(event) => setForeignDraft((current) => ({ ...current, tax_disputed: event.target.checked }))} /><span>Foreign tax is disputed / not final</span></label>
                </div>
                <button type="button" className={styles.secondaryButton} onClick={addForeignIncome}><Plus size={17} /> Add foreign income</button>
                <div className={styles.itemList}>
                  {taxInput.foreign_income.map((item) => <article key={item.income_id} className={styles.itemCard}><div><strong>{item.asset_name}</strong><span>{item.country_code} · {item.income_type} · withholding {inr(item.foreign_tax_paid_inr)}</span></div><div>{inr(item.gross_income_inr)}</div><button type="button" onClick={() => setTaxInput((current) => ({ ...current, foreign_income: current.foreign_income.filter((entry) => entry.income_id !== item.income_id) }))}><Trash2 size={16} /></button></article>)}
                  {!taxInput.foreign_income.length ? <EmptyState>No foreign ordinary income added.</EmptyState> : null}
                </div>
                <label className={styles.claimBox}><input type="checkbox" checked={taxInput.tax_credits.claim_estimated_foreign_tax_credit} onChange={(event) => setTaxInput((current) => ({ ...current, tax_credits: { ...current.tax_credits, claim_estimated_foreign_tax_credit: event.target.checked } }))} /><span><strong>Apply estimated foreign tax credit</strong><small>The calculator applies only the lower eligible amount. Filing still requires Form 67/FSI/TR review.</small></span></label>
              </div>
            </div>
          ) : null}

          {activeStep === 3 ? (
            <div className={styles.stepContent}>
              <SectionHeading icon={Home} title="Property, losses and taxes already paid" description="Add self-occupied or let-out property, brought-forward capital losses, and credits such as TDS/TCS." />
              <div className={styles.subsection}>
                <h3>House property</h3>
                <div className={styles.gridThree}>
                  <Field label="Property label"><input value={propertyDraft.property_id} onChange={(event) => setPropertyDraft((current) => ({ ...current, property_id: event.target.value }))} placeholder="Home / Rental 1" /></Field>
                  <Field label="Use"><select value={propertyDraft.kind} onChange={(event) => setPropertyDraft((current) => ({ ...current, kind: event.target.value as HousePropertyInput["kind"] }))}><option value="self_occupied">Self occupied</option><option value="let_out">Let out</option></select></Field>
                  <Field label="Ownership share"><input type="number" min="0" max="1" step="0.01" value={propertyDraft.ownership_share} onChange={(event) => setPropertyDraft((current) => ({ ...current, ownership_share: numberValue(event.target.value) }))} /></Field>
                  <Field label="Gross annual rent"><MoneyInput value={propertyDraft.gross_annual_rent} onChange={(value) => setPropertyDraft((current) => ({ ...current, gross_annual_rent: value }))} /></Field>
                  <Field label="Municipal taxes paid"><MoneyInput value={propertyDraft.municipal_taxes_paid} onChange={(value) => setPropertyDraft((current) => ({ ...current, municipal_taxes_paid: value }))} /></Field>
                  <Field label="Home-loan interest"><MoneyInput value={propertyDraft.home_loan_interest} onChange={(value) => setPropertyDraft((current) => ({ ...current, home_loan_interest: value }))} /></Field>
                </div>
                <button type="button" className={styles.secondaryButton} onClick={addProperty}><Plus size={17} /> Add property</button>
                <div className={styles.itemList}>{taxInput.house_properties.map((property) => <article key={property.property_id} className={styles.itemCard}><div><strong>{property.property_id}</strong><span>{property.kind.replace("_", " ")} · {Math.round(property.ownership_share * 100)}% share</span></div><div>{inr(property.home_loan_interest)} interest</div><button type="button" onClick={() => setTaxInput((current) => ({ ...current, house_properties: current.house_properties.filter((item) => item.property_id !== property.property_id) }))}><Trash2 size={16} /></button></article>)}</div>
              </div>

              <div className={styles.subsection}>
                <h3>Brought-forward capital losses</h3>
                <div className={styles.gridTwo}>
                  <Field label="Short-term capital loss"><MoneyInput value={taxInput.brought_forward_losses.short_term_capital_loss} onChange={(value) => setTaxInput((current) => ({ ...current, brought_forward_losses: { ...current.brought_forward_losses, short_term_capital_loss: value } }))} /></Field>
                  <Field label="Long-term capital loss"><MoneyInput value={taxInput.brought_forward_losses.long_term_capital_loss} onChange={(value) => setTaxInput((current) => ({ ...current, brought_forward_losses: { ...current.brought_forward_losses, long_term_capital_loss: value } }))} /></Field>
                </div>
              </div>

              <div className={styles.subsection}>
                <h3>Tax credits already paid</h3>
                <div className={styles.gridTwo}>
                  <Field label="TDS"><MoneyInput value={taxInput.tax_credits.tds} onChange={(value) => setTaxInput((current) => ({ ...current, tax_credits: { ...current.tax_credits, tds: value } }))} /></Field>
                  <Field label="TCS"><MoneyInput value={taxInput.tax_credits.tcs} onChange={(value) => setTaxInput((current) => ({ ...current, tax_credits: { ...current.tax_credits, tcs: value } }))} /></Field>
                  <Field label="Advance tax"><MoneyInput value={taxInput.tax_credits.advance_tax} onChange={(value) => setTaxInput((current) => ({ ...current, tax_credits: { ...current.tax_credits, advance_tax: value } }))} /></Field>
                  <Field label="Self-assessment tax"><MoneyInput value={taxInput.tax_credits.self_assessment_tax} onChange={(value) => setTaxInput((current) => ({ ...current, tax_credits: { ...current.tax_credits, self_assessment_tax: value } }))} /></Field>
                </div>
              </div>
            </div>
          ) : null}

          {activeStep === 4 ? (
            <div className={styles.stepContent}>
              <SectionHeading icon={ReceiptText} title="Review and calculate" description="The deterministic endpoint runs first. Hermes is called only after the calculation and opportunity IDs are fixed." />
              <div className={styles.reviewGrid}>
                <article><span>Gross salary</span><strong>{inr(taxInput.income.gross_salary)}</strong></article>
                <article><span>Current holdings</span><strong>{taxInput.unrealised_positions.length}</strong><small>Unrealised {inr(totalUnrealised)}</small></article>
                <article><span>Realised sales</span><strong>{taxInput.capital_transactions.length}</strong><small>Net {inr(totalRealised)}</small></article>
                <article><span>Foreign income entries</span><strong>{taxInput.foreign_income.length}</strong><small>{taxInput.taxpayer.has_foreign_assets ? "Foreign disclosure flag on" : "No foreign asset flag"}</small></article>
                <article><span>Properties</span><strong>{taxInput.house_properties.length}</strong></article>
                <article><span>Credits paid</span><strong>{inr(taxInput.tax_credits.tds + taxInput.tax_credits.tcs + taxInput.tax_credits.advance_tax + taxInput.tax_credits.self_assessment_tax)}</strong></article>
              </div>
              <Field label="Instructions to the tax advisor" hint="Hermes uses this as the primary strategy instruction. Requests for debt, property, foreign, unconventional, or conservative methods expand and prioritise deterministic scenario cards; legal and mathematical claims remain validated.">
                <textarea value={userInstructions} onChange={(event) => setUserInstructions(event.target.value)} rows={5} />
              </Field>
              <div className={styles.reviewNotice}><ShieldCheck size={20} /><div><strong>Calculation boundary</strong><p>Hermes may explore broad and high-risk strategies requested here, but every displayed number comes from a deterministic scenario. It cannot invent tax savings, rates, or opportunity IDs.</p></div></div>
              <button type="button" className={styles.calculateButton} onClick={calculate} disabled={isCalculating}>
                {isCalculating ? <Loader2 size={19} className={styles.spin} /> : <Calculator size={19} />}
                {isCalculating ? "Calculating and asking Hermes…" : "Calculate tax and generate advice + plan"}
              </button>
            </div>
          ) : null}

          <div className={styles.formFooter}>
            <button type="button" className={styles.ghostButton} disabled={activeStep === 0} onClick={() => setActiveStep((value) => Math.max(0, value - 1))}>Previous</button>
            {activeStep < steps.length - 1 ? <button type="button" className={styles.primaryButton} onClick={() => setActiveStep((value) => Math.min(steps.length - 1, value + 1))}>Continue <ChevronRight size={17} /></button> : null}
          </div>
        </div>

        <aside className={styles.summaryPanel}>
          <div className={styles.summaryHeader}><Landmark size={19} /><div><span>Live input summary</span><strong>TY 2026–27</strong></div></div>
          <dl>
            <div><dt>Salary</dt><dd>{inr(taxInput.income.gross_salary, true)}</dd></div>
            <div><dt>Other regular income</dt><dd>{inr(taxInput.income.interest_income + taxInput.income.dividend_income + taxInput.income.business_or_professional_income + taxInput.income.other_regular_income, true)}</dd></div>
            <div><dt>Realised gain/loss</dt><dd className={totalRealised >= 0 ? styles.positive : styles.negative}>{inr(totalRealised, true)}</dd></div>
            <div><dt>Unrealised gain/loss</dt><dd className={totalUnrealised >= 0 ? styles.positive : styles.negative}>{inr(totalUnrealised, true)}</dd></div>
            <div><dt>Foreign assets</dt><dd>{taxInput.taxpayer.has_foreign_assets ? "Yes" : "No"}</dd></div>
          </dl>
          <div className={styles.summaryTip}><Sparkles size={17} /><p>Current value minus invested amount is used only for planning opportunities. It does not become taxable until a sale is entered.</p></div>
        </aside>
      </section>

      {analysis ? (
        <Results
          analysis={analysis}
          advice={advice}
          agentError={agentError}
          opportunities={analysis.opportunities}
          positions={taxInput.unrealised_positions}
        />
      ) : null}

      <footer className={styles.disclaimer}>
        Planning estimate only. This service does not file a return, fetch AIS/26AS, determine treaty eligibility, or replace a qualified Indian tax professional.
      </footer>
    </main>
  );
}

function Results({
  analysis,
  advice,
  agentError,
  opportunities,
  positions,
}: {
  analysis: DeterministicAnalysis;
  advice: TaxAgentAdvice | null;
  agentError: string | null;
  opportunities: PlanningOpportunity[];
  positions: InvestmentPositionInput[];
}) {
  const result = analysis.calculation;
  const opportunityById = new Map(opportunities.map((item) => [item.opportunity_id, item]));
  const schedules = [
    result.foreign_tax.schedule_fa_required ? "FA" : null,
    result.foreign_tax.schedule_fsi_required ? "FSI" : null,
    result.foreign_tax.schedule_tr_required ? "TR" : null,
    result.foreign_tax.form_67_required ? "Form 67" : null,
  ].filter(Boolean);

  return (
    <section className={styles.results}>
      <div className={styles.resultsTitle}><span>Calculation {result.calculation_id}</span><h2>Your deterministic tax result</h2><p>All values below were produced before Hermes was invoked.</p></div>
      <div className={styles.resultCards}>
        <article className={styles.resultPrimary}><span>Net tax payable</span><strong>{inr(result.net_tax_payable)}</strong><small>Total liability {inr(result.total_tax_liability)} minus credits {inr(result.tax_credits)}</small></article>
        <article><span>Total income</span><strong>{inr(result.total_income)}</strong><small>Regular {inr(result.regular_taxable_income)} · special {inr(result.special_rate_taxable_income)}</small></article>
        <article><span>Foreign tax credit used</span><strong>{inr(result.foreign_tax.credit_used)}</strong><small>Estimated allowable {inr(result.foreign_tax.estimated_allowable_credit)}</small></article>
        <article><span>Refund due</span><strong>{inr(result.refund_due)}</strong><small>{result.professional_review_required ? "Professional review flagged" : "No mandatory review flag"}</small></article>
      </div>

      <div className={styles.resultsColumns}>
        <article className={styles.resultPanel}>
          <div className={styles.panelTitle}><ReceiptText size={18} /><h3>Calculation trace</h3></div>
          <div className={styles.traceList}>{result.line_items.map((item) => <details key={item.line_id}><summary><span>{item.label}</span><strong>{inr(item.amount)}</strong></summary><p>{item.formula}</p><small>{item.rule_ids.join(" · ")}</small></details>)}</div>
        </article>
        <article className={styles.resultPanel}>
          <div className={styles.panelTitle}><Globe2 size={18} /><h3>Foreign reporting</h3></div>
          <dl className={styles.foreignGrid}>
            <div><dt>Foreign ordinary income</dt><dd>{inr(result.foreign_tax.foreign_ordinary_income)}</dd></div>
            <div><dt>Foreign tax paid</dt><dd>{inr(result.foreign_tax.foreign_tax_paid)}</dd></div>
            <div><dt>Indian tax attributable</dt><dd>{inr(result.foreign_tax.estimated_indian_tax_attributable)}</dd></div>
            <div><dt>Return form hint</dt><dd>{result.foreign_tax.itr_form_hint}</dd></div>
          </dl>
          <div className={styles.scheduleRow}>{schedules.length ? schedules.map((item) => <span key={item}>{item}</span>) : <span>No foreign schedule flags</span>}</div>
          <p className={styles.panelNote}>Foreign share gains are visible in the capital-gains trace; Indian 112A exemption is not applied to the foreign-equity bucket.</p>
        </article>
      </div>

      {positions.length ? (
        <article className={styles.holdingTracePanel}>
          <div className={styles.panelTitle}><WalletCards size={18} /><h3>Unrealised holdings planning trace</h3></div>
          <p className={styles.panelNote}>These holdings were accounted for as planning inputs. They do not increase current taxable income until an actual sale is entered.</p>
          <div className={styles.holdingTraceList}>{positions.map((position) => {
            const projection = opportunityById.get(`opp-unrealised-exit-${position.position_id}`);
            const gainOrLoss = position.current_value - position.amount_invested;
            return <details key={position.position_id} open>
              <summary>
                <span><strong>{position.asset_name}</strong><small>{categoryLabels[position.tax_category]}</small></span>
                <span className={gainOrLoss >= 0 ? styles.positive : styles.negative}>{inr(gainOrLoss)}</span>
              </summary>
              <div className={styles.holdingTraceGrid}>
                <span>Invested <strong>{inr(position.amount_invested)}</strong></span>
                <span>Current value <strong>{inr(position.current_value)}</strong></span>
                <span>Current-tax treatment <strong>Excluded until sale</strong></span>
                <span>Country / currency <strong>{position.country_code} / {position.native_currency}</strong></span>
              </div>
              {projection ? <div className={styles.mathBox}><strong>Hypothetical exit scenario</strong>{projection.calculations.map((line) => <span key={line}>{line}</span>)}</div> : <p className={styles.panelNote}>No exit projection was produced because the position has no gain/loss, lacks a reviewed tax classification, or falls outside the selected tax year.</p>}
            </details>;
          })}</div>
        </article>
      ) : null}

      {result.warnings.length ? <div className={styles.warningList}>{result.warnings.map((warning) => <div key={warning}><AlertTriangle size={16} /><span>{warning}</span></div>)}</div> : null}

      <div className={styles.adviceHeader}><Sparkles size={20} /><div><span>Hermes tax-savings advisor</span><h2>Advice and action plan</h2></div></div>
      <p className={styles.riskLegend}>Risk labels describe the additional financial and execution risk of the action. “No risk” means no new market or debt exposure in the model; filing, eligibility, and professional-review caveats can still remain.</p>
      {agentError ? <div className={styles.agentError}><AlertTriangle size={18} /><div><strong>Hermes advice unavailable</strong><p>{agentError}</p><small>The deterministic result and opportunities remain valid and visible.</small></div></div> : null}
      {advice ? <>
        <div className={styles.instructionResponse}><strong>Response to your instructions</strong><p>{advice.instruction_response}</p>{advice.instruction_conflicts.length ? <ul>{advice.instruction_conflicts.map((item) => <li key={item}>{item}</li>)}</ul> : null}</div>
        <p className={styles.agentSummary}>{advice.summary}</p>
        <div className={styles.recommendationList}>{advice.recommendations.map((recommendation) => {
          const proof = opportunityById.get(recommendation.opportunity_id);
          const riskLevel = proof?.risk_level ?? "medium_risk";
          const riskLabel = riskLevel.replace("_", " ").toUpperCase();
          const riskClass = `risk${riskLevel.split("_").map((part) => part[0].toUpperCase() + part.slice(1)).join("")}`;
          return <article key={recommendation.opportunity_id} className={`${styles.recommendationCard} ${styles[riskClass] ?? ""}`}>
            <div className={styles.priorityRow}>
              <div className={styles.badgeGroup}><span className={styles.riskBadge}>{riskLabel}</span><span className={styles.stanceBadge}>{recommendation.stance}</span></div>
              <small>{recommendation.opportunity_id}</small>
            </div>
            <h3>{proof?.title ?? recommendation.action}</h3>
            {proof?.risk_summary ? <div className={styles.riskSummary}><AlertTriangle size={15} /><span>{proof.risk_summary}</span></div> : null}
            <p>{recommendation.rationale}</p>
            <div className={styles.mathBox}><strong>Mathematical evidence</strong>{recommendation.mathematical_evidence.map((line) => <span key={line}>{line}</span>)}</div>
            <p><strong>Action:</strong> {recommendation.action}</p>
            {recommendation.caveats.length ? <details><summary>Constraints and caveats</summary><ul>{recommendation.caveats.map((item) => <li key={item}>{item}</li>)}</ul></details> : null}
          </article>;
        })}</div>
        {advice.plan.length ? <div className={styles.planSection}><div className={styles.panelTitle}><CheckCircle2 size={18} /><h3>Sequenced plan</h3></div><ol>{advice.plan.map((step) => <li key={`${step.sequence}-${step.opportunity_id}`}><div><span>{step.timeframe}</span><strong>{step.action}</strong><p><b>Success check:</b> {step.success_check}</p>{step.caveats.length ? <small>{step.caveats.join(" · ")}</small> : null}</div></li>)}</ol></div> : null}
        <p className={styles.agentDisclaimer}>{advice.disclaimer}</p>
      </> : (
        <div className={styles.opportunityGrid}>{opportunities.map((opportunity) => {
          const currentReduction = moneyNumber(opportunity.current_year_tax_delta);
          const futureReduction = moneyNumber(opportunity.estimated_future_tax_delta);
          const futureCost = moneyNumber(opportunity.estimated_future_tax_cost);
          const impact = currentReduction > 0
            ? `${inr(currentReduction)} current-year reduction`
            : futureReduction > 0
              ? `${inr(futureReduction)} estimated future reduction`
              : futureCost > 0
                ? `${inr(futureCost)} projected exit tax cost`
                : "Review action";
          return <article key={opportunity.opportunity_id} className={styles[`risk${opportunity.risk_level.split("_").map((part) => part[0].toUpperCase() + part.slice(1)).join("")}`] ?? ""}><span className={styles.riskBadge}>{opportunity.risk_level.replace("_", " ").toUpperCase()}</span><h3>{opportunity.title}</h3><p>{opportunity.risk_summary}</p><p>{opportunity.action}</p><strong>{impact}</strong></article>;
        })}</div>
      )}
    </section>
  );
}
