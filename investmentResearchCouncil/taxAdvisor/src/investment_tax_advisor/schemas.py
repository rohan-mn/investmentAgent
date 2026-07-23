from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Money = Annotated[Decimal, Field(max_digits=20, decimal_places=2)]
Rate = Annotated[Decimal, Field(ge=Decimal('0'), le=Decimal('1'))]


class ResidentialStatus(str, Enum):
    RESIDENT = 'resident'
    NRI = 'nri'
    RNOR = 'rnor'


class PropertyKind(str, Enum):
    SELF_OCCUPIED = 'self_occupied'
    LET_OUT = 'let_out'


class GainTerm(str, Enum):
    SHORT = 'short'
    LONG = 'long'


class TaxCategory(str, Enum):
    EQUITY_111A_112A = 'equity_111a_112a'
    FOREIGN_EQUITY = 'foreign_equity'
    OTHER_STCG_SLAB = 'other_stcg_slab'
    OTHER_LTCG_12_5 = 'other_ltcg_12_5'
    SPECIFIED_MUTUAL_FUND_SLAB = 'specified_mutual_fund_slab'
    VDA_30 = 'vda_30'


class ForeignIncomeType(str, Enum):
    DIVIDEND = 'dividend'
    INTEREST = 'interest'
    OTHER = 'other'


class TaxpayerProfile(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tax_year: Literal['2026-27'] = '2026-27'
    date_of_birth: date
    residential_status: ResidentialStatus = ResidentialStatus.RESIDENT
    has_foreign_income: bool = False
    has_foreign_assets: bool = False
    has_business_or_professional_income: bool = False


class IncomeDetails(BaseModel):
    model_config = ConfigDict(extra='forbid')
    gross_salary: Money = Decimal('0')
    basic_salary: Money = Decimal('0')
    dearness_allowance_for_retirement_benefits: Money = Decimal('0')
    employer_nps_contribution: Money = Decimal('0')
    business_or_professional_income: Money = Decimal('0')
    interest_income: Money = Decimal('0')
    dividend_income: Money = Decimal('0')
    other_regular_income: Money = Decimal('0')
    exempt_income: Money = Decimal('0')

    @field_validator('*')
    @classmethod
    def amounts_must_be_non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Income fields must be non-negative; use dedicated loss fields.')
        return value

    @model_validator(mode='after')
    def contribution_cannot_exceed_salary(self) -> 'IncomeDetails':
        if self.employer_nps_contribution > self.gross_salary:
            raise ValueError('Employer NPS contribution cannot exceed gross salary.')
        return self


class ForeignIncomeItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    income_id: str = Field(min_length=1, max_length=100)
    asset_name: str = Field(min_length=1, max_length=200)
    country_code: str = Field(min_length=2, max_length=2, pattern=r'^[A-Z]{2}$')
    income_type: ForeignIncomeType
    gross_income_inr: Money
    foreign_tax_paid_inr: Money = Decimal('0')
    treaty_credit_cap_inr: Money | None = None
    native_currency: str = Field(default='USD', min_length=3, max_length=3, pattern=r'^[A-Z]{3}$')
    conversion_note: str | None = Field(default=None, max_length=500)
    tax_disputed: bool = False

    @field_validator('gross_income_inr', 'foreign_tax_paid_inr')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Foreign-income amounts must be non-negative.')
        return value


class HouseProperty(BaseModel):
    model_config = ConfigDict(extra='forbid')
    property_id: str = Field(min_length=1, max_length=100)
    kind: PropertyKind
    ownership_share: Rate = Decimal('1')
    gross_annual_rent: Money = Decimal('0')
    municipal_taxes_paid: Money = Decimal('0')
    home_loan_interest: Money = Decimal('0')

    @field_validator('gross_annual_rent', 'municipal_taxes_paid', 'home_loan_interest')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Property amounts must be non-negative.')
        return value

    @model_validator(mode='after')
    def validate_kind(self) -> 'HouseProperty':
        if self.kind == PropertyKind.SELF_OCCUPIED and self.gross_annual_rent:
            raise ValueError('A self-occupied property cannot have gross annual rent.')
        return self


class CapitalTransaction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    transaction_id: str = Field(min_length=1, max_length=100)
    fund_id: str | None = None
    asset_name: str = Field(min_length=1, max_length=200)
    acquisition_date: date
    sale_date: date
    term: GainTerm | None = None
    tax_category: TaxCategory | None = None
    sale_consideration: Money
    cost_of_acquisition: Money
    transfer_expenses: Money = Decimal('0')
    stt_paid: bool = False
    classification_basis: str | None = None
    country_code: str = Field(default='IN', min_length=2, max_length=2, pattern=r'^[A-Z]{2}$')
    native_currency: str = Field(default='INR', min_length=3, max_length=3, pattern=r'^[A-Z]{3}$')
    conversion_note: str | None = Field(default=None, max_length=500)

    @field_validator('sale_consideration', 'cost_of_acquisition', 'transfer_expenses')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Capital transaction amounts must be non-negative.')
        return value

    @model_validator(mode='after')
    def validate_transaction(self) -> 'CapitalTransaction':
        if self.sale_date <= self.acquisition_date:
            raise ValueError('Sale date must be after acquisition date.')
        if self.tax_category == TaxCategory.EQUITY_111A_112A and not self.stt_paid:
            raise ValueError('Equity 111A/112A treatment requires stt_paid=true.')
        if self.tax_category == TaxCategory.FOREIGN_EQUITY and self.country_code == 'IN':
            raise ValueError('foreign_equity requires a non-IN country_code.')
        return self

    @property
    def gain_or_loss(self) -> Decimal:
        return self.sale_consideration - self.cost_of_acquisition - self.transfer_expenses

    def resolved_term(self, category: TaxCategory) -> GainTerm:
        days = (self.sale_date - self.acquisition_date).days
        if category == TaxCategory.EQUITY_111A_112A:
            derived = GainTerm.LONG if days > 365 else GainTerm.SHORT
        elif category == TaxCategory.FOREIGN_EQUITY:
            derived = GainTerm.LONG if days > 730 else GainTerm.SHORT
        elif category == TaxCategory.SPECIFIED_MUTUAL_FUND_SLAB:
            derived = GainTerm.SHORT
        elif self.term is not None:
            derived = self.term
        else:
            derived = GainTerm.LONG if days > 730 else GainTerm.SHORT
        if self.term is not None and self.term != derived and category in {
            TaxCategory.EQUITY_111A_112A,
            TaxCategory.FOREIGN_EQUITY,
            TaxCategory.SPECIFIED_MUTUAL_FUND_SLAB,
        }:
            raise ValueError(
                f'Term mismatch for {self.transaction_id}: input={self.term.value}, derived={derived.value}.'
            )
        return derived


class InvestmentPosition(BaseModel):
    model_config = ConfigDict(extra='forbid')
    position_id: str = Field(min_length=1, max_length=100)
    fund_id: str | None = None
    asset_name: str = Field(min_length=1, max_length=200)
    acquisition_date: date
    expected_term_on_sale: GainTerm | None = None
    tax_category: TaxCategory | None = None
    amount_invested: Money
    current_value: Money
    stt_expected: bool = False
    country_code: str = Field(default='IN', min_length=2, max_length=2, pattern=r'^[A-Z]{2}$')
    native_currency: str = Field(default='INR', min_length=3, max_length=3, pattern=r'^[A-Z]{3}$')

    @field_validator('amount_invested', 'current_value')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Position amounts must be non-negative.')
        return value

    @property
    def unrealised_gain_or_loss(self) -> Decimal:
        return self.current_value - self.amount_invested


class BroughtForwardLosses(BaseModel):
    model_config = ConfigDict(extra='forbid')
    short_term_capital_loss: Money = Decimal('0')
    long_term_capital_loss: Money = Decimal('0')

    @field_validator('*')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Brought-forward losses must be entered as positive amounts.')
        return value


class TaxCredits(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tds: Money = Decimal('0')
    tcs: Money = Decimal('0')
    advance_tax: Money = Decimal('0')
    self_assessment_tax: Money = Decimal('0')
    claim_estimated_foreign_tax_credit: bool = False

    @field_validator('tds', 'tcs', 'advance_tax', 'self_assessment_tax')
    @classmethod
    def non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Tax credits must be non-negative.')
        return value

    @property
    def domestic_total(self) -> Decimal:
        return self.tds + self.tcs + self.advance_tax + self.self_assessment_tax


class TaxCalculationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    taxpayer: TaxpayerProfile
    income: IncomeDetails = Field(default_factory=IncomeDetails)
    foreign_income: list[ForeignIncomeItem] = Field(default_factory=list)
    house_properties: list[HouseProperty] = Field(default_factory=list)
    capital_transactions: list[CapitalTransaction] = Field(default_factory=list)
    unrealised_positions: list[InvestmentPosition] = Field(default_factory=list)
    brought_forward_losses: BroughtForwardLosses = Field(default_factory=BroughtForwardLosses)
    tax_credits: TaxCredits = Field(default_factory=TaxCredits)

    @model_validator(mode='after')
    def consistency(self) -> 'TaxCalculationRequest':
        if self.income.business_or_professional_income > 0 and not self.taxpayer.has_business_or_professional_income:
            raise ValueError('Set taxpayer.has_business_or_professional_income=true when business income is entered.')
        has_foreign = bool(self.foreign_income) or any(t.country_code != 'IN' for t in self.capital_transactions)
        has_foreign_asset = any(p.country_code != 'IN' for p in self.unrealised_positions) or any(
            t.country_code != 'IN' for t in self.capital_transactions
        )
        if has_foreign and not self.taxpayer.has_foreign_income:
            raise ValueError('Set taxpayer.has_foreign_income=true when foreign income or gains are entered.')
        if has_foreign_asset and not self.taxpayer.has_foreign_assets:
            raise ValueError('Set taxpayer.has_foreign_assets=true when foreign investments are entered.')
        return self


class TaxLineItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    line_id: str
    label: str
    amount: Money
    formula: str
    rule_ids: list[str] = Field(default_factory=list)


class CapitalGainBreakdown(BaseModel):
    model_config = ConfigDict(extra='forbid')
    realised_gains_before_setoff: dict[str, Money]
    current_year_losses: dict[str, Money]
    losses_used: dict[str, Money]
    taxable_gains_after_setoff: dict[str, Money]
    losses_carried_forward: dict[str, Money]
    equity_ltcg_exemption_used: Money
    foreign_realised_gain: Money = Decimal('0')
    transaction_results: list[dict[str, Any]]


class ForeignTaxSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    foreign_ordinary_income: Money = Decimal('0')
    foreign_tax_paid: Money = Decimal('0')
    estimated_indian_tax_attributable: Money = Decimal('0')
    estimated_allowable_credit: Money = Decimal('0')
    credit_used: Money = Decimal('0')
    schedule_fa_required: bool = False
    schedule_fsi_required: bool = False
    schedule_tr_required: bool = False
    form_67_required: bool = False
    itr_form_hint: str = 'ITR-2 or ITR-3'


class TaxCalculationResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    calculation_id: str
    rule_pack_id: str
    tax_year: str
    currency: Literal['INR'] = 'INR'
    taxable_salary: Money
    eligible_employer_nps_deduction: Money
    house_property_income: Money
    disallowed_house_property_loss: Money
    other_regular_income: Money
    capital_gains: CapitalGainBreakdown
    foreign_tax: ForeignTaxSummary
    regular_taxable_income: Money
    special_rate_taxable_income: Money
    total_income: Money
    slab_tax_before_rebate: Money
    resident_rebate: Money
    resident_rebate_marginal_relief: Money
    special_rate_tax: Money
    tax_before_surcharge_and_cess: Money
    surcharge: Money
    cess: Money
    total_tax_liability: Money
    tax_credits: Money
    net_tax_payable: Money
    refund_due: Money
    line_items: list[TaxLineItem]
    warnings: list[str]
    professional_review_required: bool
    rule_source_ids: list[str]


class RiskLevel(str, Enum):
    NO_RISK = 'no_risk'
    LOW_RISK = 'low_risk'
    MEDIUM_RISK = 'medium_risk'
    HIGH_RISK = 'high_risk'


class StrategyClass(str, Enum):
    TAX_SAVING = 'tax_saving'
    TAX_EFFICIENCY = 'tax_efficiency'
    COMPLIANCE = 'compliance'
    WEALTH_SCENARIO = 'wealth_scenario'
    RESEARCH_ONLY = 'research_only'


class OpportunityType(str, Enum):
    EMPLOYER_NPS = 'employer_nps_section_124'
    LTCG_EXEMPTION_HARVEST = 'equity_ltcg_exemption_harvest'
    TAX_LOSS_HARVEST = 'tax_loss_harvest'
    LOSS_CARRY_FORWARD = 'loss_carry_forward'
    HOME_LOAN_MYTH = 'self_occupied_home_loan_new_regime'
    ENTITY_REVIEW = 'entity_structure_professional_review'
    FOREIGN_TAX_CREDIT = 'foreign_tax_credit_form_67'
    FOREIGN_DISCLOSURE = 'foreign_asset_disclosure'
    UNREALISED_EXIT_PLAN = 'unrealised_holding_exit_plan'
    LEVERAGED_PROPERTY = 'leveraged_property_scenario'
    TAX_EFFICIENT_FUND = 'tax_efficient_fund_review'


class PlanningOpportunity(BaseModel):
    model_config = ConfigDict(extra='forbid')
    opportunity_id: str
    opportunity_type: OpportunityType
    title: str
    action: str
    risk_level: RiskLevel = RiskLevel.LOW_RISK
    risk_summary: str = 'Review eligibility, execution, liquidity, and documentation before acting.'
    strategy_class: StrategyClass = StrategyClass.TAX_SAVING
    default_stance: Literal['execute', 'consider', 'avoid', 'review'] = 'consider'
    current_year_tax_delta: Money = Decimal('0')
    estimated_future_tax_delta: Money = Decimal('0')
    estimated_future_tax_cost: Money = Decimal('0')
    amount_required_or_reallocated: Money = Decimal('0')
    calculations: list[str]
    assumptions: list[str]
    caveats: list[str]
    rule_ids: list[str]
    professional_review_required: bool = False


class PropertyStrategyScenario(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scenario_id: str = Field(min_length=1, max_length=100)
    jurisdiction: Literal['IN', 'AE', 'SG']
    label: str = Field(min_length=1, max_length=160)
    purchase_price_inr: Money = Decimal('10000000')
    down_payment_rate: Rate = Decimal('0.25')
    annual_interest_rate: Rate = Decimal('0.085')
    loan_tenure_years: int = Field(default=20, ge=1, le=40)
    annual_gross_rent_inr: Money = Decimal('360000')
    annual_operating_costs_inr: Money = Decimal('60000')
    annual_local_property_tax_inr: Money = Decimal('0')
    acquisition_costs_inr: Money = Decimal('0')
    fx_and_remittance_costs_inr: Money = Decimal('0')
    estimated_foreign_tax_paid_inr: Money = Decimal('0')
    property_use: Literal['let_out', 'self_occupied'] = 'let_out'

    @field_validator(
        'purchase_price_inr',
        'annual_gross_rent_inr',
        'annual_operating_costs_inr',
        'annual_local_property_tax_inr',
        'acquisition_costs_inr',
        'fx_and_remittance_costs_inr',
        'estimated_foreign_tax_paid_inr',
    )
    @classmethod
    def scenario_amounts_non_negative(cls, value: Decimal) -> Decimal:
        if value < 0:
            raise ValueError('Strategy scenario amounts must be non-negative.')
        return value

    @model_validator(mode='after')
    def validate_scenario(self) -> 'PropertyStrategyScenario':
        if self.purchase_price_inr <= 0:
            raise ValueError('Property purchase price must be positive.')
        if self.property_use == 'self_occupied' and self.annual_gross_rent_inr > 0:
            raise ValueError('A self-occupied property scenario cannot include annual rent.')
        return self


class StrategyPreferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    broad_advice: bool = True
    allow_debt: bool = True
    allow_foreign_assets: bool = True
    allow_entity_structuring: bool = True
    property_scenarios: list[PropertyStrategyScenario] = Field(default_factory=list)


class TaxAdviceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    calculation: TaxCalculationResult
    opportunities: list[PlanningOpportunity]
    user_instructions: str | None = Field(default=None, max_length=4000)
    strategy_preferences: StrategyPreferences = Field(default_factory=StrategyPreferences)


class AgentRecommendation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    opportunity_id: str
    priority: Literal['high', 'medium', 'low']
    stance: Literal['execute', 'consider', 'avoid', 'review'] = 'consider'
    action: str
    rationale: str
    mathematical_evidence: list[str] = Field(min_length=1)
    caveats: list[str]


class AgentPlanStep(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sequence: int = Field(ge=1)
    opportunity_id: str
    timeframe: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=1)
    success_check: str = Field(min_length=1)
    caveats: list[str] = Field(default_factory=list)


AUTHORITATIVE_ADVISOR_DISCLAIMER = (
    'This output provides tax-planning advice and an action plan based on the entered '
    'data and deterministic model. It is not a substitute for personalised return '
    'preparation, legal opinion, or advice from a qualified tax professional.'
)


class TaxAgentAdvice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    calculation_id: str
    instruction_response: str = ''
    instruction_conflicts: list[str] = Field(default_factory=list)
    summary: str
    recommendations: list[AgentRecommendation]
    plan: list[AgentPlanStep] = Field(default_factory=list)
    warnings: list[str]
    professional_review_topics: list[str]
    disclaimer: str = AUTHORITATIVE_ADVISOR_DISCLAIMER
