from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from .calculator import TaxCalculator, money
from .schemas import (
    HouseProperty,
    OpportunityType,
    PlanningOpportunity,
    PropertyKind,
    PropertyStrategyScenario,
    RiskLevel,
    StrategyClass,
    StrategyPreferences,
    TaxCalculationRequest,
    TaxCalculationResult,
)

ZERO = Decimal("0")
ONE = Decimal("1")
TWELVE = Decimal("12")


@dataclass(frozen=True)
class InstructionFlags:
    broad: bool
    allow_debt: bool
    allow_foreign: bool
    wants_property: bool
    wants_funds: bool
    jurisdictions: tuple[str, ...]


def _contains(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def parse_instruction_flags(user_instructions: str | None) -> InstructionFlags:
    text = re.sub(r"\s+", " ", (user_instructions or "").lower()).strip()
    broad = _contains(
        text,
        (
            "unconventional",
            "any means",
            "anything",
            "all options",
            "aggressive",
            "do not restrict",
            "don't restrict",
        ),
    )
    avoid_debt = _contains(
        text,
        ("avoid debt", "no debt", "without debt", "do not take debt", "don't take debt"),
    )
    debt_requested = _contains(
        text,
        ("debt", "loan", "mortgage", "leverage", "leveraged", "borrow"),
    )
    property_requested = _contains(
        text,
        ("property", "real estate", "house", "home loan", "rental", "rent it out"),
    )
    funds_requested = _contains(
        text,
        ("etf", "fund", "mutual fund", "elss", "investment advice", "invest"),
    )
    jurisdictions: list[str] = []
    if _contains(text, ("india", "indian")):
        jurisdictions.append("IN")
    if _contains(text, ("dubai", "uae", "emirates")):
        jurisdictions.append("AE")
    if "singapore" in text:
        jurisdictions.append("SG")
    if broad and not jurisdictions:
        jurisdictions = ["IN", "AE", "SG"]
    return InstructionFlags(
        broad=broad,
        allow_debt=(debt_requested or broad) and not avoid_debt,
        allow_foreign=(broad or bool({"AE", "SG"}.intersection(jurisdictions))) and not _contains(
            text, ("no foreign", "avoid foreign", "india only")
        ),
        wants_property=property_requested or (broad and not avoid_debt),
        wants_funds=funds_requested or broad,
        jurisdictions=tuple(dict.fromkeys(jurisdictions)),
    )


def default_property_scenario(jurisdiction: str) -> PropertyStrategyScenario:
    # These are deliberately labelled illustrative assumptions, not current market facts.
    presets = {
        "IN": dict(
            label="Illustrative INR 1 crore India rental property",
            down_payment_rate=Decimal("0.25"),
            annual_interest_rate=Decimal("0.085"),
            annual_gross_rent_inr=Decimal("360000"),
            annual_operating_costs_inr=Decimal("60000"),
            annual_local_property_tax_inr=Decimal("20000"),
            acquisition_costs_inr=Decimal("700000"),
            fx_and_remittance_costs_inr=ZERO,
        ),
        "AE": dict(
            label="Illustrative INR 1 crore-equivalent Dubai rental property",
            down_payment_rate=Decimal("0.40"),
            annual_interest_rate=Decimal("0.060"),
            annual_gross_rent_inr=Decimal("600000"),
            annual_operating_costs_inr=Decimal("120000"),
            annual_local_property_tax_inr=ZERO,
            acquisition_costs_inr=Decimal("800000"),
            fx_and_remittance_costs_inr=Decimal("100000"),
        ),
        "SG": dict(
            label="Illustrative INR 1 crore-equivalent Singapore rental property",
            down_payment_rate=Decimal("0.40"),
            annual_interest_rate=Decimal("0.040"),
            annual_gross_rent_inr=Decimal("300000"),
            annual_operating_costs_inr=Decimal("75000"),
            annual_local_property_tax_inr=Decimal("30000"),
            acquisition_costs_inr=ZERO,
            fx_and_remittance_costs_inr=Decimal("100000"),
        ),
    }
    if jurisdiction not in presets:
        raise ValueError(f"Unsupported property-scenario jurisdiction: {jurisdiction}")
    values = presets[jurisdiction]
    return PropertyStrategyScenario(
        scenario_id=f"default-property-{jurisdiction.lower()}",
        jurisdiction=jurisdiction,  # type: ignore[arg-type]
        purchase_price_inr=Decimal("10000000"),
        loan_tenure_years=20,
        property_use="let_out",
        **values,
    )


class ExploratoryStrategyEngine:
    """Builds broader strategy cards, while keeping every number deterministic.

    Hermes may decide whether to execute, consider, review, or avoid a supplied card. It
    cannot create its own scenario numbers. Default property assumptions are illustrations,
    not scraped market data, and are always surfaced in the proof packet.
    """

    def __init__(self, calculator: TaxCalculator) -> None:
        self.calculator = calculator

    def generate(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
        user_instructions: str | None,
        preferences: StrategyPreferences | None,
    ) -> list[PlanningOpportunity]:
        prefs = preferences or StrategyPreferences()
        flags = parse_instruction_flags(user_instructions)
        opportunities: list[PlanningOpportunity] = []

        allow_debt = prefs.allow_debt or flags.allow_debt
        allow_foreign = prefs.allow_foreign_assets or flags.allow_foreign
        wants_property = flags.wants_property or bool(prefs.property_scenarios)

        scenarios = list(prefs.property_scenarios)
        if wants_property and allow_debt and not scenarios:
            requested = list(flags.jurisdictions) or ["IN"]
            scenarios = [default_property_scenario(code) for code in requested]

        for scenario in scenarios:
            if not allow_debt:
                continue
            if scenario.jurisdiction != "IN" and not allow_foreign:
                continue
            opportunities.append(self._leveraged_property(request, baseline, scenario))

        if flags.wants_funds:
            opportunities.append(self._new_regime_fund_guardrail(baseline))

        return opportunities

    def _leveraged_property(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
        scenario: PropertyStrategyScenario,
    ) -> PlanningOpportunity:
        price = scenario.purchase_price_inr
        down_payment = price * scenario.down_payment_rate
        loan = price - down_payment
        emi = self._emi(loan, scenario.annual_interest_rate, scenario.loan_tenure_years)
        annual_debt_service = emi * TWELVE
        first_year_interest = self._first_year_interest(
            loan,
            scenario.annual_interest_rate,
            scenario.loan_tenure_years,
            emi,
        )
        noi = max(
            scenario.annual_gross_rent_inr
            - scenario.annual_operating_costs_inr
            - scenario.annual_local_property_tax_inr,
            ZERO,
        )
        annual_cash_flow = noi - annual_debt_service
        dscr = noi / annual_debt_service if annual_debt_service > 0 else ZERO
        initial_cash = (
            down_payment
            + scenario.acquisition_costs_inr
            + scenario.fx_and_remittance_costs_inr
        )
        cash_on_cash = annual_cash_flow / initial_cash if initial_cash > 0 else ZERO

        synthetic_request = request.model_copy(deep=True)
        synthetic_request.house_properties.append(
            HouseProperty(
                property_id=f"strategy-{scenario.scenario_id}",
                kind=(
                    PropertyKind.LET_OUT
                    if scenario.property_use == "let_out"
                    else PropertyKind.SELF_OCCUPIED
                ),
                ownership_share=ONE,
                gross_annual_rent=(
                    scenario.annual_gross_rent_inr
                    if scenario.property_use == "let_out"
                    else ZERO
                ),
                municipal_taxes_paid=scenario.annual_local_property_tax_inr,
                home_loan_interest=first_year_interest,
            )
        )
        scenario_result = self.calculator.calculate(synthetic_request)
        tax_reduction = max(baseline.total_tax_liability - scenario_result.total_tax_liability, ZERO)
        tax_cost = max(scenario_result.total_tax_liability - baseline.total_tax_liability, ZERO)

        jurisdiction_name = {"IN": "India", "AE": "Dubai / UAE", "SG": "Singapore"}[
            scenario.jurisdiction
        ]
        incomplete_foreign_model = scenario.jurisdiction != "IN"
        stance = "avoid" if annual_cash_flow < 0 and tax_reduction <= 0 else "consider"
        if incomplete_foreign_model:
            stance = "review"

        caveats = [
            "This is an illustrative scenario using visible assumptions, not a live property listing or current lender quote.",
            "Capital appreciation, vacancy, repairs, insurance, brokerage, sale costs and refinancing are not modelled unless included in the entered operating/acquisition costs.",
            "A tax reduction of INR 0 means the property should not be described as a tax-saving purchase under this scenario.",
        ]
        if scenario.jurisdiction == "IN":
            caveats.append(
                "Under the selected new-regime model, a house-property loss is not set off against salary or another income head."
            )
        else:
            caveats.extend(
                [
                    "The calculation estimates only the India-side income-tax effect; local acquisition, ownership, rental and sale taxes require jurisdiction-specific review.",
                    "Foreign property may require LRS/FEMA banking checks, Schedule FA/FSI/TR disclosures, foreign-exchange risk management and foreign tax-credit review.",
                ]
            )
        if scenario.jurisdiction == "SG":
            caveats.append(
                "Singapore buyer eligibility and buyer-stamp-duty/additional-buyer-stamp-duty costs are deliberately not assumed; do not execute this scenario until those costs are inserted."
            )

        return PlanningOpportunity(
            opportunity_id=f"opp-leveraged-property-{scenario.scenario_id}",
            opportunity_type=OpportunityType.LEVERAGED_PROPERTY,
            title=scenario.label,
            action=(
                f"Treat the {jurisdiction_name} property as a leveraged wealth scenario, not an automatic tax deduction. "
                "Verify the assumptions and proceed only if the after-tax cash flow, liquidity reserve and legal review are acceptable."
            ),
            risk_level=RiskLevel.HIGH_RISK,
            risk_summary=(
                "High leverage and illiquidity; the model can produce negative annual cash flow. "
                + (
                    "It also carries foreign-exchange, cross-border tax and disclosure risk."
                    if incomplete_foreign_model
                    else "It also carries vacancy, rate, maintenance and property-price risk."
                )
            ),
            strategy_class=StrategyClass.WEALTH_SCENARIO,
            default_stance=stance,  # type: ignore[arg-type]
            current_year_tax_delta=money(tax_reduction),
            estimated_future_tax_cost=money(tax_cost),
            amount_required_or_reallocated=money(initial_cash),
            calculations=[
                f"Illustrative purchase price = INR {money(price)}; initial cash including entered costs = INR {money(initial_cash)}.",
                f"Loan = INR {money(loan)} at {self._percent(scenario.annual_interest_rate)} for {scenario.loan_tenure_years} years.",
                f"Monthly EMI = INR {money(emi)}; annual debt service = INR {money(annual_debt_service)}.",
                f"Gross annual rent = INR {money(scenario.annual_gross_rent_inr)}; NOI after entered operating/property costs = INR {money(noi)}.",
                f"First-year pre-tax cash flow = INR {money(annual_cash_flow)}; DSCR = {self._ratio(dscr)}; cash-on-cash return = {self._percent(cash_on_cash)}.",
                f"First-year interest used in the tax scenario = INR {money(first_year_interest)}.",
                f"Baseline tax = INR {baseline.total_tax_liability}; property-scenario tax = INR {scenario_result.total_tax_liability}.",
                f"Modelled current-year tax reduction = INR {money(tax_reduction)}; modelled tax increase = INR {money(tax_cost)}.",
            ],
            assumptions=[
                f"Jurisdiction = {jurisdiction_name}; all scenario cash flows are entered/modelled in INR.",
                f"Down payment = {self._percent(scenario.down_payment_rate)}; annual loan rate = {self._percent(scenario.annual_interest_rate)}.",
                f"Annual rent = INR {money(scenario.annual_gross_rent_inr)}; annual operating costs = INR {money(scenario.annual_operating_costs_inr)}.",
                "No appreciation or sale profit is assumed in the current-year tax calculation.",
            ],
            caveats=caveats,
            rule_ids=[
                "IN-TY2026-27-SECTION-202-HOUSE-PROPERTY-LOSS-NO-CROSS-SET-OFF",
                *(
                    ["RBI-LRS-FOREIGN-IMMOVABLE-PROPERTY", "IN-SCHEDULE-FA-FSI-TR-REVIEW"]
                    if incomplete_foreign_model
                    else []
                ),
            ],
            professional_review_required=True,
        )

    @staticmethod
    def _new_regime_fund_guardrail(baseline: TaxCalculationResult) -> PlanningOpportunity:
        return PlanningOpportunity(
            opportunity_id="opp-new-regime-fund-deduction-guardrail",
            opportunity_type=OpportunityType.TAX_EFFICIENT_FUND,
            title="Use funds for portfolio goals, not an invented new-regime deduction",
            action=(
                "Use the holding-level exit, LTCG-harvest and loss-harvest calculations when available. "
                "Do not claim a current-year deduction merely because a product is marketed as tax-saving."
            ),
            risk_level=RiskLevel.NO_RISK,
            risk_summary=(
                "No additional investment or debt is required for this guardrail. Product, market and liquidity risk still apply if a separate investment is made."
            ),
            strategy_class=StrategyClass.TAX_EFFICIENCY,
            default_stance="review",
            calculations=[
                f"Baseline tax under the selected new regime = INR {baseline.total_tax_liability}.",
                "Modelled deduction from buying an unspecified ETF, ELSS or mutual fund = INR 0.",
            ],
            assumptions=[
                "The user remains in the default new regime and no separately supported deduction applies to the proposed product."
            ],
            caveats=[
                "A fund can still be appropriate for investment objectives, but tax efficiency and a tax deduction are different claims.",
                "The exact tax category of an Indian ETF or fund must be reviewed rather than inferred only from its name or underlying index.",
            ],
            rule_ids=["IN-TY2026-27-SECTION-202-CHAPTER-VIII-DEDUCTION-LIMITS"],
        )

    @staticmethod
    def _emi(principal: Decimal, annual_rate: Decimal, years: int) -> Decimal:
        if principal <= 0:
            return ZERO
        months = years * 12
        monthly_rate = annual_rate / TWELVE
        if monthly_rate == 0:
            return (principal / Decimal(months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        factor = (ONE + monthly_rate) ** months
        value = principal * monthly_rate * factor / (factor - ONE)
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _first_year_interest(
        principal: Decimal,
        annual_rate: Decimal,
        years: int,
        emi: Decimal,
    ) -> Decimal:
        del years
        balance = principal
        monthly_rate = annual_rate / TWELVE
        interest_total = ZERO
        for _ in range(12):
            interest = balance * monthly_rate
            principal_component = max(emi - interest, ZERO)
            interest_total += interest
            balance = max(balance - principal_component, ZERO)
        return interest_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _percent(value: Decimal) -> str:
        return f"{(value * Decimal('100')).quantize(Decimal('0.01'))}%"

    @staticmethod
    def _ratio(value: Decimal) -> str:
        return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
