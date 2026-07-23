from __future__ import annotations

from datetime import date
from decimal import Decimal

from .calculator import TaxCalculator, money
from .schemas import (
    CapitalTransaction,
    GainTerm,
    OpportunityType,
    PlanningOpportunity,
    PropertyKind,
    RiskLevel,
    StrategyClass,
    StrategyPreferences,
    TaxCalculationRequest,
    TaxCalculationResult,
    TaxCategory,
)
from .strategy_scenarios import ExploratoryStrategyEngine


ZERO = Decimal("0")


class TaxOpportunityEngine:
    """Creates only opportunities whose arithmetic is produced by deterministic code."""

    def __init__(self, calculator: TaxCalculator | None = None) -> None:
        self.calculator = calculator or TaxCalculator()
        self.exploratory = ExploratoryStrategyEngine(self.calculator)

    def generate(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult | None = None,
        user_instructions: str | None = None,
        strategy_preferences: StrategyPreferences | None = None,
    ) -> list[PlanningOpportunity]:
        baseline = baseline or self.calculator.calculate(request)
        if baseline.calculation_id != self.calculator.calculate(request).calculation_id:
            raise ValueError("Baseline result does not match the supplied tax inputs.")

        opportunities: list[PlanningOpportunity] = []
        opportunities.extend(self._employer_nps(request, baseline))
        opportunities.extend(self._unrealised_exit_plans(request, baseline))
        opportunities.extend(self._ltcg_exemption_harvest(request, baseline))
        opportunities.extend(self._tax_loss_harvest(request, baseline))
        opportunities.extend(self._loss_carry_forward(baseline))
        opportunities.extend(self._home_loan_new_regime(request, baseline))
        opportunities.extend(self._foreign_tax_credit(request, baseline))
        opportunities.extend(self._foreign_disclosure(request, baseline))
        opportunities.extend(self._entity_review(request))
        opportunities.extend(
            self.exploratory.generate(
                request,
                baseline,
                user_instructions=user_instructions,
                preferences=strategy_preferences,
            )
        )
        self._decorate_risk_metadata(opportunities)
        return opportunities

    def _employer_nps(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        nps_rate = self.calculator.rules.decimal("employer_nps_limit_rate")
        eligible_pay = (
            request.income.basic_salary
            + request.income.dearness_allowance_for_retirement_benefits
        )
        cap = eligible_pay * nps_rate
        gap = max(cap - request.income.employer_nps_contribution, ZERO)
        gap = min(gap, request.income.gross_salary - request.income.employer_nps_contribution)
        if gap <= 0:
            return []

        scenario = request.model_copy(deep=True)
        scenario.income.employer_nps_contribution += gap
        scenario_result = self.calculator.calculate(scenario)
        savings = max(baseline.total_tax_liability - scenario_result.total_tax_liability, ZERO)
        if savings <= 0:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-employer-nps-section-124",
                opportunity_type=OpportunityType.EMPLOYER_NPS,
                title="Use remaining employer NPS Section 124 capacity",
                action=(
                    "Ask the employer whether existing CTC can be reallocated to an eligible employer "
                    "NPS contribution without increasing total compensation."
                ),
                current_year_tax_delta=money(savings),
                amount_required_or_reallocated=money(gap),
                calculations=[
                    f"Eligible cap = 14% x INR {money(eligible_pay)} = INR {money(cap)}.",
                    f"Unused eligible contribution = INR {money(gap)}.",
                    f"Baseline tax = INR {baseline.total_tax_liability}; scenario tax = INR {scenario_result.total_tax_liability}.",
                    f"Deterministic current-year tax reduction = INR {money(savings)}.",
                ],
                assumptions=[
                    "The contribution is made by the employer and qualifies under the applicable employer-NPS rule.",
                    "The scenario keeps gross salary/CTC constant and changes only the eligible employer contribution component.",
                ],
                caveats=[
                    "NPS money is retirement-oriented and has withdrawal and liquidity constraints.",
                    "Payroll structure and employer policy must permit the reallocation.",
                ],
                rule_ids=["IN-TY2026-27-SECTION-124-EMPLOYER-NPS-14PCT"],
            )
        ]

    def _unrealised_exit_plans(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        """Model each current holding as a hypothetical sale without taxing it now.

        The entered current value remains unrealised in the baseline. This scenario exists
        only so the UI and Hermes can explain how that holding may affect tax if sold by
        the end of the selected tax year at the entered current value.
        """
        opportunities: list[PlanningOpportunity] = []
        planning_sale_date = date(2027, 3, 31)
        for position in request.unrealised_positions:
            gain_or_loss = position.unrealised_gain_or_loss
            if gain_or_loss == ZERO:
                continue
            category = self._position_category(position.fund_id, position.tax_category)
            if category is None:
                continue
            if position.acquisition_date >= planning_sale_date:
                continue

            synthetic = CapitalTransaction(
                transaction_id=f"planning-exit-{position.position_id}",
                fund_id=position.fund_id,
                asset_name=position.asset_name,
                acquisition_date=position.acquisition_date,
                sale_date=planning_sale_date,
                term=position.expected_term_on_sale,
                tax_category=category,
                sale_consideration=position.current_value,
                cost_of_acquisition=position.amount_invested,
                transfer_expenses=ZERO,
                stt_paid=position.stt_expected,
                classification_basis="hypothetical tax-year-end exit planning scenario",
                country_code=position.country_code,
                native_currency=position.native_currency,
                conversion_note=(
                    "Planning scenario uses the INR values entered for the current holding."
                    if position.country_code != "IN"
                    else None
                ),
            )
            scenario = request.model_copy(deep=True)
            scenario.capital_transactions.append(synthetic)
            scenario_result = self.calculator.calculate(scenario)
            projected_cost = max(
                scenario_result.total_tax_liability - baseline.total_tax_liability,
                ZERO,
            )
            projected_reduction = max(
                baseline.total_tax_liability - scenario_result.total_tax_liability,
                ZERO,
            )
            resolved_term = synthetic.resolved_term(category)
            treatment = (
                "gain" if gain_or_loss > 0 else "loss"
            )
            opportunities.append(
                PlanningOpportunity(
                    opportunity_id=f"opp-unrealised-exit-{position.position_id}",
                    opportunity_type=OpportunityType.UNREALISED_EXIT_PLAN,
                    title=f"Plan the tax impact of selling {position.asset_name}",
                    action=(
                        "Keep this amount outside the current tax liability unless an actual sale occurs. "
                        "Before selling, compare the deterministic hypothetical exit tax with liquidity, "
                        "portfolio, transaction-cost, and holding-period objectives."
                    ),
                    estimated_future_tax_delta=money(projected_reduction),
                    estimated_future_tax_cost=money(projected_cost),
                    calculations=[
                        f"Amount invested = INR {money(position.amount_invested)}.",
                        f"Entered current value = INR {money(position.current_value)}.",
                        f"Unrealised {treatment} = INR {money(abs(gain_or_loss))}.",
                        f"Baseline tax without sale = INR {baseline.total_tax_liability}.",
                        f"Hypothetical tax after sale on 2027-03-31 = INR {scenario_result.total_tax_liability}.",
                        f"Estimated incremental tax cost = INR {money(projected_cost)}; estimated tax reduction = INR {money(projected_reduction)}.",
                        f"Tax category = {category.value}; derived term = {resolved_term.value}.",
                    ],
                    assumptions=[
                        "The holding is sold on 2027-03-31 at the current INR value entered by the user.",
                        "The selected tax classification and STT expectation are correct.",
                    ],
                    caveats=[
                        "This is a hypothetical exit scenario, not current taxable income.",
                        "Future market value, transaction charges, exit loads, tax law, and holding period may differ.",
                        "An India-listed fund tracking overseas shares is not automatically treated as a direct US share; classification must be reviewed separately.",
                    ],
                    rule_ids=["IN-TY2026-27-REALISATION-BOUNDARY"],
                    professional_review_required=category in {
                        TaxCategory.FOREIGN_EQUITY,
                        TaxCategory.OTHER_STCG_SLAB,
                        TaxCategory.OTHER_LTCG_12_5,
                        TaxCategory.SPECIFIED_MUTUAL_FUND_SLAB,
                    },
                )
            )
        return opportunities

    def _ltcg_exemption_harvest(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        annual_exemption = self.calculator.rules.decimal(
            "capital_gains", "equity_111a_112a", "long_term_annual_exemption"
        )
        unused = max(annual_exemption - baseline.capital_gains.equity_ltcg_exemption_used, ZERO)
        eligible_unrealised_gain = ZERO
        position_names: list[str] = []
        for position in request.unrealised_positions:
            category = self._position_category(position.fund_id, position.tax_category)
            if (
                category == TaxCategory.EQUITY_111A_112A
                and self._position_term(position, category) == GainTerm.LONG
                and position.stt_expected
                and position.unrealised_gain_or_loss > 0
            ):
                eligible_unrealised_gain += position.unrealised_gain_or_loss
                position_names.append(position.asset_name)
        harvestable = min(unused, eligible_unrealised_gain)
        if harvestable <= 0:
            return []
        rate = self.calculator.rules.decimal(
            "capital_gains", "equity_111a_112a", "long_term_rate"
        )
        estimated_future_tax = harvestable * rate
        return [
            PlanningOpportunity(
                opportunity_id="opp-equity-ltcg-exemption-harvest",
                opportunity_type=OpportunityType.LTCG_EXEMPTION_HARVEST,
                title="Review equity LTCG exemption harvesting",
                action=(
                    "Consider realising only the identified long-term equity gain within the unused annual "
                    "exemption, and rebalance only if it remains consistent with the investment plan."
                ),
                estimated_future_tax_delta=money(estimated_future_tax),
                amount_required_or_reallocated=ZERO,
                calculations=[
                    f"Annual exemption = INR {money(annual_exemption)}.",
                    f"Exemption already used = INR {baseline.capital_gains.equity_ltcg_exemption_used}.",
                    f"Harvestable gain = min(unused exemption, eligible unrealised gain) = INR {money(harvestable)}.",
                    f"Estimated future tax avoided before cess = INR {money(harvestable)} x 12.5% = INR {money(estimated_future_tax)}.",
                    f"Eligible positions considered: {', '.join(position_names)}.",
                ],
                assumptions=[
                    "The position remains eligible for section 112A-equivalent treatment and STT conditions are met.",
                    "The future tax rate remains 12.5% and the realised gain resets cost basis as expected.",
                ],
                caveats=[
                    "This is an estimated future benefit, not a current-year tax refund.",
                    "Brokerage, exit loads, tracking error, market movement and anti-avoidance considerations may outweigh the benefit.",
                ],
                rule_ids=["IN-TY2026-27-EQUITY-LTCG-EXEMPTION-125000"],
                professional_review_required=True,
            )
        ]

    def _tax_loss_harvest(
        self,
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        opportunities: list[PlanningOpportunity] = []
        for position in request.unrealised_positions:
            loss = -position.unrealised_gain_or_loss
            if loss <= 0:
                continue
            category = self._position_category(position.fund_id, position.tax_category)
            if category is None or category == TaxCategory.VDA_30:
                continue
            synthetic = CapitalTransaction(
                transaction_id=f"planning-sale-{position.position_id}",
                fund_id=position.fund_id,
                asset_name=position.asset_name,
                acquisition_date=position.acquisition_date,
                sale_date=date(2027, 3, 31),
                term=position.expected_term_on_sale,
                tax_category=category,
                sale_consideration=position.current_value,
                cost_of_acquisition=position.amount_invested,
                transfer_expenses=ZERO,
                stt_paid=position.stt_expected,
                classification_basis="planning scenario from unrealised position",
                country_code=position.country_code,
                native_currency=position.native_currency,
                conversion_note=(
                    "Planning scenario uses the INR values supplied for the current position."
                    if position.country_code != "IN"
                    else None
                ),
            )
            scenario = request.model_copy(deep=True)
            scenario.capital_transactions.append(synthetic)
            scenario_result = self.calculator.calculate(scenario)
            savings = max(baseline.total_tax_liability - scenario_result.total_tax_liability, ZERO)
            carry_forward_added = (
                scenario_result.capital_gains.losses_carried_forward["short_term_capital_loss"]
                + scenario_result.capital_gains.losses_carried_forward["long_term_capital_loss"]
                - baseline.capital_gains.losses_carried_forward["short_term_capital_loss"]
                - baseline.capital_gains.losses_carried_forward["long_term_capital_loss"]
            )
            opportunities.append(
                PlanningOpportunity(
                    opportunity_id=f"opp-tax-loss-harvest-{position.position_id}",
                    opportunity_type=OpportunityType.TAX_LOSS_HARVEST,
                    title=f"Review loss harvesting for {position.asset_name}",
                    action=(
                        "Consider realising the loss only if selling or replacing the position also makes "
                        "investment sense; do not trade solely because a tax saving is displayed."
                    ),
                    current_year_tax_delta=money(savings),
                    amount_required_or_reallocated=ZERO,
                    calculations=[
                        f"Unrealised loss modelled = INR {money(loss)}.",
                        f"Baseline tax = INR {baseline.total_tax_liability}; scenario tax = INR {scenario_result.total_tax_liability}.",
                        f"Current-year tax reduction = INR {money(savings)}.",
                        f"Additional modelled loss carried forward = INR {money(max(carry_forward_added, ZERO))}.",
                    ],
                    assumptions=[
                        "The position is sold at the entered current value before the tax-year end.",
                        "The supplied tax category, holding term and STT status are correct.",
                    ],
                    caveats=[
                        "A carried-forward loss has value only if future eligible gains arise and filing conditions are met.",
                        "Transaction costs, exit loads, market exposure and replacement-asset differences are not included.",
                    ],
                    rule_ids=["IN-TY2026-27-CAPITAL-LOSS-SETOFF"],
                    professional_review_required=True,
                )
            )
        return opportunities

    @staticmethod
    def _loss_carry_forward(baseline: TaxCalculationResult) -> list[PlanningOpportunity]:
        stcl = baseline.capital_gains.losses_carried_forward["short_term_capital_loss"]
        ltcl = baseline.capital_gains.losses_carried_forward["long_term_capital_loss"]
        total = stcl + ltcl
        if total <= 0:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-preserve-capital-losses",
                opportunity_type=OpportunityType.LOSS_CARRY_FORWARD,
                title="Preserve eligible capital-loss carry-forwards",
                action=(
                    "Ensure the return and capital-gains schedules are filed correctly and on time so that "
                    "eligible unabsorbed losses are not inadvertently lost."
                ),
                calculations=[
                    f"Modelled STCL carried forward = INR {stcl}.",
                    f"Modelled LTCL carried forward = INR {ltcl}.",
                    f"Total modelled carry-forward = INR {money(total)}.",
                ],
                assumptions=["The losses are legally eligible and supported by complete transaction records."],
                caveats=[
                    "This engine does not determine return-filing due dates, audit applicability or historical expiry of each loss lot."
                ],
                rule_ids=["IN-TY2026-27-CAPITAL-LOSS-CARRY-FORWARD"],
                professional_review_required=True,
            )
        ]

    @staticmethod
    def _home_loan_new_regime(
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        self_occupied_interest = sum(
            (
                property_input.home_loan_interest * property_input.ownership_share
                for property_input in request.house_properties
                if property_input.kind == PropertyKind.SELF_OCCUPIED
            ),
            ZERO,
        )
        if self_occupied_interest <= 0:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-no-self-occupied-home-loan-deduction",
                opportunity_type=OpportunityType.HOME_LOAN_MYTH,
                title="Do not take a self-occupied home loan solely for new-regime tax savings",
                action=(
                    "Evaluate the home loan on housing need, financing cost and property economics; this "
                    "engine assigns no new-regime deduction to the entered self-occupied interest."
                ),
                calculations=[
                    f"Entered self-occupied interest = INR {money(self_occupied_interest)}.",
                    f"Tax deduction modelled = INR 0; disallowed house-property amount = INR {baseline.disallowed_house_property_loss}.",
                ],
                assumptions=["The property is correctly classified as self-occupied and the new regime is used."],
                caveats=["Let-out property treatment and old-regime comparisons are different and are not implied by this warning."],
                rule_ids=["IN-TY2026-27-SELF-OCCUPIED-INTEREST-NOT-ALLOWED"],
            )
        ]


    @staticmethod
    def _foreign_tax_credit(
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        summary = baseline.foreign_tax
        if summary.estimated_allowable_credit <= 0 or summary.credit_used > 0:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-foreign-tax-credit-form-67",
                opportunity_type=OpportunityType.FOREIGN_TAX_CREDIT,
                title="Review and claim eligible foreign tax credit",
                action=(
                    "Reconcile the foreign withholding certificates, Indian tax attributable and treaty limits; "
                    "then complete Form 67 and Schedule TR/FSI when legally eligible."
                ),
                current_year_tax_delta=money(summary.estimated_allowable_credit),
                calculations=[
                    f"Foreign tax entered = INR {summary.foreign_tax_paid}.",
                    f"Estimated Indian tax attributable = INR {summary.estimated_indian_tax_attributable}.",
                    f"Estimated allowable credit = lower eligible amount = INR {summary.estimated_allowable_credit}.",
                    f"Credit currently used in the calculation = INR {summary.credit_used}.",
                ],
                assumptions=[
                    "The taxpayer is resident and the foreign tax is final, supported and not disputed.",
                    "The treaty cap entered for each item is correct; absent a cap, the foreign tax paid is used as the item-level ceiling.",
                ],
                caveats=[
                    "The credit is an estimate and must be reconciled country-by-country and source-by-source.",
                    "Form 67 timing, documentary evidence and DTAA eligibility require filing review.",
                ],
                rule_ids=["IN-TY2026-27-RULE-128-FORM-67"],
                professional_review_required=True,
            )
        ]

    @staticmethod
    def _foreign_disclosure(
        request: TaxCalculationRequest,
        baseline: TaxCalculationResult,
    ) -> list[PlanningOpportunity]:
        summary = baseline.foreign_tax
        schedules = []
        if summary.schedule_fa_required:
            schedules.append("Schedule FA")
        if summary.schedule_fsi_required:
            schedules.append("Schedule FSI")
        if summary.schedule_tr_required:
            schedules.append("Schedule TR")
        if not schedules:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-foreign-asset-disclosure",
                opportunity_type=OpportunityType.FOREIGN_DISCLOSURE,
                title="Prepare foreign asset and income disclosures",
                action=(
                    f"Prepare {', '.join(schedules)} records and use {summary.itr_form_hint}; retain acquisition, "
                    "peak/value, income, withholding and INR-conversion evidence."
                ),
                calculations=[
                    f"Foreign ordinary income included = INR {summary.foreign_ordinary_income}.",
                    f"Net realised foreign gain/loss entered = INR {baseline.capital_gains.foreign_realised_gain}.",
                    f"Foreign tax entered = INR {summary.foreign_tax_paid}.",
                    f"Disclosure flags produced: {', '.join(schedules)}; return-form hint: {summary.itr_form_hint}.",
                ],
                assumptions=[
                    "The taxpayer's residential status and foreign asset ownership flags are correct.",
                    "All foreign amounts have been translated to INR using the applicable exchange-rate rule.",
                ],
                caveats=[
                    "This service does not generate an income-tax return or populate every Schedule FA field.",
                    "Foreign ESOPs, brokerage cash accounts, trusts, signing authority and beneficial ownership may need additional entries."
                ],
                rule_ids=["IN-TY2026-27-SCHEDULE-FA-FSI-TR"],
                professional_review_required=True,
            )
        ]

    @staticmethod
    def _entity_review(request: TaxCalculationRequest) -> list[PlanningOpportunity]:
        income = request.income.business_or_professional_income
        if income <= 0:
            return []
        return [
            PlanningOpportunity(
                opportunity_id="opp-entity-structure-review-only",
                opportunity_type=OpportunityType.ENTITY_REVIEW,
                title="Model entity structure only for genuine business activity",
                action=(
                    "Obtain a separate person-versus-proprietorship/LLP/company model covering entity tax, "
                    "owner extraction, GST, payroll, accounting, audit and closure costs."
                ),
                calculations=[
                    f"Business/professional income requiring a separate model = INR {money(income)}.",
                    "Tax saving reported by this engine = INR 0 because no deterministic entity-tax model is installed.",
                ],
                assumptions=["The entered income arises from genuine business or professional activity."],
                caveats=[
                    "Creating an entity solely to relabel personal investment income may be ineffective or non-compliant.",
                    "No LLC, LLP or company recommendation should be issued without a jurisdiction-specific combined tax model."
                ],
                rule_ids=["IN-ENTITY-MODEL-REQUIRED"],
                professional_review_required=True,
            )
        ]

    @staticmethod
    def _position_term(position, category: TaxCategory) -> GainTerm:
        if position.expected_term_on_sale is not None:
            return position.expected_term_on_sale
        days = (date(2027, 3, 31) - position.acquisition_date).days
        if category == TaxCategory.EQUITY_111A_112A:
            return GainTerm.LONG if days > 365 else GainTerm.SHORT
        if category == TaxCategory.FOREIGN_EQUITY:
            return GainTerm.LONG if days > 730 else GainTerm.SHORT
        if category == TaxCategory.SPECIFIED_MUTUAL_FUND_SLAB:
            return GainTerm.SHORT
        return GainTerm.LONG if days > 730 else GainTerm.SHORT

    def _position_category(
        self,
        fund_id: str | None,
        explicit: TaxCategory | None,
    ) -> TaxCategory | None:
        if explicit is not None:
            return explicit
        if fund_id is None:
            return None
        return self.calculator.instrument_registry.resolve(fund_id, date(2027, 3, 31))

    @staticmethod
    def _decorate_risk_metadata(opportunities: list[PlanningOpportunity]) -> None:
        metadata = {
            OpportunityType.EMPLOYER_NPS: (
                RiskLevel.LOW_RISK,
                StrategyClass.TAX_SAVING,
                "Low implementation risk, but NPS has lock-in, liquidity and market-allocation risk.",
            ),
            OpportunityType.LTCG_EXEMPTION_HARVEST: (
                RiskLevel.MEDIUM_RISK,
                StrategyClass.TAX_EFFICIENCY,
                "A sale and repurchase can create market, transaction-cost, tracking and timing risk.",
            ),
            OpportunityType.TAX_LOSS_HARVEST: (
                RiskLevel.MEDIUM_RISK,
                StrategyClass.TAX_EFFICIENCY,
                "Realising a loss changes portfolio exposure and can create re-entry and price risk.",
            ),
            OpportunityType.LOSS_CARRY_FORWARD: (
                RiskLevel.NO_RISK,
                StrategyClass.COMPLIANCE,
                "No new capital or debt is required; the main risk is losing the benefit through incorrect or late filing.",
            ),
            OpportunityType.HOME_LOAN_MYTH: (
                RiskLevel.NO_RISK,
                StrategyClass.TAX_EFFICIENCY,
                "This is a guardrail against taking debt for a deduction the selected model does not allow.",
            ),
            OpportunityType.FOREIGN_TAX_CREDIT: (
                RiskLevel.LOW_RISK,
                StrategyClass.TAX_SAVING,
                "No market risk is added, but documentary, treaty, timing and credit-denial risk remain.",
            ),
            OpportunityType.FOREIGN_DISCLOSURE: (
                RiskLevel.NO_RISK,
                StrategyClass.COMPLIANCE,
                "No investment action is required; accurate and timely foreign-asset reporting is the key risk control.",
            ),
            OpportunityType.ENTITY_REVIEW: (
                RiskLevel.HIGH_RISK,
                StrategyClass.RESEARCH_ONLY,
                "Entity creation adds compliance cost, legal substance, extraction-tax and closure risk.",
            ),
            OpportunityType.UNREALISED_EXIT_PLAN: (
                RiskLevel.MEDIUM_RISK,
                StrategyClass.TAX_EFFICIENCY,
                "Selling changes market exposure and may create transaction, timing and reinvestment risk.",
            ),
        }
        for opportunity in opportunities:
            if opportunity.opportunity_type not in metadata:
                continue
            risk, strategy_class, summary = metadata[opportunity.opportunity_type]
            opportunity.risk_level = risk
            opportunity.strategy_class = strategy_class
            opportunity.risk_summary = summary
            if opportunity.opportunity_type in {
                OpportunityType.HOME_LOAN_MYTH,
                OpportunityType.ENTITY_REVIEW,
            }:
                opportunity.default_stance = "avoid" if opportunity.opportunity_type == OpportunityType.HOME_LOAN_MYTH else "review"

