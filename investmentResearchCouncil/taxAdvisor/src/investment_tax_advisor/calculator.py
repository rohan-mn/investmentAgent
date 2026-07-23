from __future__ import annotations

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal

from .capital_gains import CapitalGainsEngine
from .rules import InstrumentTaxProfileRegistry, RulePackLoader, TaxRulePack
from .schemas import (
    ForeignTaxSummary,
    PropertyKind,
    ResidentialStatus,
    TaxCalculationRequest,
    TaxCalculationResult,
    TaxLineItem,
)


ZERO = Decimal("0")
PAISE = Decimal("0.01")
TEN_RUPEES = Decimal("10")


def money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def round_nearest_ten(value: Decimal) -> Decimal:
    return (value / TEN_RUPEES).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * TEN_RUPEES


class TaxCalculator:
    """Deterministic planning calculator for Indian individual new-regime tax."""

    def __init__(
        self,
        rules: TaxRulePack | None = None,
        instrument_registry: InstrumentTaxProfileRegistry | None = None,
    ) -> None:
        self.rules = rules or RulePackLoader().load()
        self.instrument_registry = instrument_registry or InstrumentTaxProfileRegistry()

    def calculate(self, request: TaxCalculationRequest) -> TaxCalculationResult:
        if request.taxpayer.tax_year != self.rules.tax_year:
            raise ValueError(
                f"Rule pack {self.rules.rule_pack_id} cannot calculate tax year "
                f"{request.taxpayer.tax_year}."
            )

        warnings: list[str] = []
        review_required = False
        line_items: list[TaxLineItem] = []

        salary = request.income.gross_salary
        standard_deduction = min(
            salary,
            self.rules.decimal("standard_deduction_salary") if salary > 0 else ZERO,
        )
        nps_cap = (
            request.income.basic_salary
            + request.income.dearness_allowance_for_retirement_benefits
        ) * self.rules.decimal("employer_nps_limit_rate")
        eligible_nps = min(request.income.employer_nps_contribution, nps_cap, salary)
        taxable_salary = max(salary - standard_deduction - eligible_nps, ZERO)

        line_items.extend(
            [
                TaxLineItem(
                    line_id="salary-standard-deduction",
                    label="Salary standard deduction",
                    amount=money(standard_deduction),
                    formula="min(gross salary, INR 75,000)",
                    rule_ids=["IN-TY2026-27-STANDARD-DEDUCTION-75000"],
                ),
                TaxLineItem(
                    line_id="salary-employer-nps",
                    label="Eligible employer NPS deduction",
                    amount=money(eligible_nps),
                    formula="min(employer contribution, 14% x (basic salary + eligible DA))",
                    rule_ids=["IN-TY2026-27-SECTION-124-EMPLOYER-NPS-14PCT"],
                ),
                TaxLineItem(
                    line_id="taxable-salary",
                    label="Taxable salary",
                    amount=money(taxable_salary),
                    formula="gross salary − standard deduction − eligible employer NPS deduction",
                    rule_ids=["IN-TY2026-27-SALARY"],
                ),
            ]
        )

        house_income = ZERO
        disallowed_house_loss = ZERO
        for property_input in request.house_properties:
            share = property_input.ownership_share
            if property_input.kind == PropertyKind.SELF_OCCUPIED:
                disallowed_interest = property_input.home_loan_interest * share
                disallowed_house_loss += disallowed_interest
                if disallowed_interest:
                    warnings.append(
                        f"Self-occupied home-loan interest of INR {money(disallowed_interest)} for "
                        f"{property_input.property_id} was not deducted under the selected new regime."
                    )
                continue

            gross_rent = property_input.gross_annual_rent * share
            municipal_tax = min(property_input.municipal_taxes_paid * share, gross_rent)
            net_annual_value = max(gross_rent - municipal_tax, ZERO)
            standard_property_deduction = net_annual_value * self.rules.decimal(
                "house_property", "let_out_standard_deduction_rate"
            )
            interest = property_input.home_loan_interest * share
            property_income = net_annual_value - standard_property_deduction - interest
            if property_income < 0:
                disallowed_house_loss += -property_income
                property_income = ZERO
                warnings.append(
                    f"Let-out property loss for {property_input.property_id} was not set off against "
                    "other heads in this new-regime planning engine."
                )
            house_income += property_income

        foreign_ordinary_income = sum(
            (item.gross_income_inr for item in request.foreign_income), ZERO
        )
        other_regular_income = (
            request.income.business_or_professional_income
            + request.income.interest_income
            + request.income.dividend_income
            + request.income.other_regular_income
            + foreign_ordinary_income
        )
        regular_before_capital = taxable_salary + house_income + other_regular_income

        capital_engine = CapitalGainsEngine(
            rules=self.rules,
            registry=self.instrument_registry,
            slab_tax=self.slab_tax,
        )
        capital = capital_engine.calculate(
            transactions=request.capital_transactions,
            brought_forward=request.brought_forward_losses,
            regular_income_before_capital_gains=regular_before_capital,
        )
        warnings.extend(capital.warnings)

        unrealised_gain_or_loss = sum(
            (position.unrealised_gain_or_loss for position in request.unrealised_positions),
            ZERO,
        )
        if request.unrealised_positions:
            warnings.append(
                f"{len(request.unrealised_positions)} unrealised position(s) were included for "
                "planning only. No capital-gains tax was charged because no sale transaction was entered."
            )

        regular_taxable_income = regular_before_capital + capital.regular_stcg
        special_rate_taxable_income = (
            capital.equity_stcg_20
            + capital.equity_ltcg_12_5
            + capital.other_ltcg_12_5
            + capital.vda_30
        )
        total_income = regular_taxable_income + special_rate_taxable_income

        slab_tax_before_rebate = self.slab_tax(regular_taxable_income)
        rebate, marginal_relief = self._resident_rebate_and_marginal_relief(
            request=request,
            total_income=total_income,
            normal_tax=slab_tax_before_rebate,
        )
        normal_tax_after_relief = max(
            slab_tax_before_rebate - rebate - marginal_relief,
            ZERO,
        )
        special_rate_tax = (
            capital.equity_stcg_20
            * self.rules.decimal("capital_gains", "equity_111a_112a", "short_term_rate")
            + capital.equity_ltcg_12_5
            * self.rules.decimal("capital_gains", "equity_111a_112a", "long_term_rate")
            + capital.other_ltcg_12_5
            * self.rules.decimal("capital_gains", "other_ltcg_12_5", "long_term_rate")
            + capital.vda_30 * self.rules.decimal("capital_gains", "vda", "rate")
        )
        tax_before_surcharge = normal_tax_after_relief + special_rate_tax
        surcharge = self._surcharge(
            total_income=total_income,
            normal_tax=normal_tax_after_relief,
            special_tax=special_rate_tax,
        )
        cess = (tax_before_surcharge + surcharge) * self.rules.decimal("cess_rate")
        unrounded_liability = tax_before_surcharge + surcharge + cess
        total_tax_liability = round_nearest_ten(unrounded_liability)

        foreign_tax = self._foreign_tax_summary(
            request=request,
            foreign_ordinary_income=foreign_ordinary_income,
            regular_taxable_income=regular_taxable_income,
            special_rate_taxable_income=special_rate_taxable_income,
            special_rate_tax=special_rate_tax,
            capital_foreign_gain=capital.breakdown.foreign_realised_gain,
        )
        credits = request.tax_credits.domestic_total + foreign_tax.credit_used
        net_tax_payable = round_nearest_ten(max(total_tax_liability - credits, ZERO))
        refund_due = round_nearest_ten(max(credits - total_tax_liability, ZERO))

        line_items.extend(
            [
                TaxLineItem(
                    line_id="house-property-income",
                    label="Taxable house-property income",
                    amount=money(house_income),
                    formula="sum of non-negative let-out property income after 30% deduction and interest",
                    rule_ids=["IN-TY2026-27-HOUSE-PROPERTY-NEW-REGIME"],
                ),
                TaxLineItem(
                    line_id="foreign-ordinary-income",
                    label="Foreign ordinary income included at slab rates",
                    amount=money(foreign_ordinary_income),
                    formula="sum of foreign dividends, interest and other foreign income entered in INR",
                    rule_ids=["IN-TY2026-27-FOREIGN-INCOME-GLOBAL-SCOPE"],
                ),
                TaxLineItem(
                    line_id="unrealised-holdings-excluded",
                    label="Unrealised holding gain/loss excluded from current tax",
                    amount=money(unrealised_gain_or_loss),
                    formula="sum(current value - amount invested); excluded because no realised sale was entered",
                    rule_ids=["IN-TY2026-27-REALISATION-BOUNDARY"],
                ),
                TaxLineItem(
                    line_id="regular-taxable-income",
                    label="Regular-rate taxable income",
                    amount=money(regular_taxable_income),
                    formula="taxable salary + house property + other regular income + foreign ordinary income + slab-rate gains",
                    rule_ids=["IN-TY2026-27-NEW-SLABS"],
                ),
                TaxLineItem(
                    line_id="slab-tax",
                    label="Slab tax before rebate",
                    amount=money(slab_tax_before_rebate),
                    formula="progressive new-regime slab calculation",
                    rule_ids=["IN-TY2026-27-NEW-SLABS"],
                ),
                TaxLineItem(
                    line_id="rebate-87a",
                    label="Section 156 rebate",
                    amount=money(rebate),
                    formula="resident rebate on normal-rate tax, subject to total-income limit",
                    rule_ids=["IN-TY2026-27-SECTION-156"],
                ),
                TaxLineItem(
                    line_id="marginal-relief-87a",
                    label="Section 156 marginal relief",
                    amount=money(marginal_relief),
                    formula="normal-rate tax limited by income exceeding INR 12 lakh",
                    rule_ids=["IN-TY2026-27-SECTION-156-MARGINAL-RELIEF"],
                ),
                TaxLineItem(
                    line_id="special-rate-tax",
                    label="Special-rate tax",
                    amount=money(special_rate_tax),
                    formula="20% Indian STT equity STCG + 12.5% taxable LTCG (including long-term foreign equity) + 30% VDA income",
                    rule_ids=["IN-TY2026-27-SPECIAL-RATES"],
                ),
                TaxLineItem(
                    line_id="surcharge",
                    label="Surcharge",
                    amount=money(surcharge),
                    formula="headline surcharge by total-income band; special-rate portion capped at 15%",
                    rule_ids=["IN-TY2026-27-SURCHARGE"],
                ),
                TaxLineItem(
                    line_id="cess",
                    label="Health and education cess",
                    amount=money(cess),
                    formula="4% x (income tax + surcharge)",
                    rule_ids=["IN-TY2026-27-CESS-4PCT"],
                ),
                TaxLineItem(
                    line_id="estimated-foreign-tax-credit",
                    label="Estimated foreign tax credit used",
                    amount=money(foreign_tax.credit_used),
                    formula="lower of eligible foreign tax and estimated Indian tax attributable; used only when claim is enabled",
                    rule_ids=["IN-TY2026-27-RULE-128-FORM-67"],
                ),
                TaxLineItem(
                    line_id="total-tax-liability",
                    label="Rounded total tax liability",
                    amount=money(total_tax_liability),
                    formula="income tax + surcharge + cess, rounded to nearest INR 10 before tax credits",
                    rule_ids=["IN-TY2026-27-FINAL-ROUNDING"],
                ),
            ]
        )

        if request.taxpayer.residential_status != ResidentialStatus.RESIDENT:
            review_required = True
            warnings.append(
                "Non-resident/RNOR calculations require source, treaty and residency review; this result is provisional."
            )
        if request.taxpayer.has_foreign_income or request.taxpayer.has_foreign_assets:
            review_required = True
            warnings.append(
                "Foreign amounts must be converted to INR using the legally applicable exchange-rate rule and supported by records; the UI stores the conversion note but does not fetch historical SBI rates."
            )
            if request.taxpayer.residential_status == ResidentialStatus.RESIDENT:
                warnings.append(
                    "Foreign assets/income may require Schedule FA, FSI and TR disclosures; foreign tax credit generally requires Form 67."
                )
        if request.income.business_or_professional_income > 0:
            warnings.append(
                "Business-income computation, depreciation, GST and entity structuring are not modelled."
            )
        if total_income > self.rules.decimal("review_thresholds", "surcharge_income"):
            review_required = True
            warnings.append(
                "Total income exceeds INR 50 lakh. Surcharge marginal relief and reporting should be professionally verified."
            )
        if capital.breakdown.current_year_losses.get("vda_loss_disallowed", ZERO) > 0:
            review_required = True
        if request.taxpayer.has_business_or_professional_income:
            review_required = True
        if foreign_tax.estimated_allowable_credit > 0 and not request.tax_credits.claim_estimated_foreign_tax_credit:
            warnings.append(
                f"An estimated foreign tax credit of up to INR {foreign_tax.estimated_allowable_credit} may be available but was not applied."
            )

        calculation_id = self._calculation_id(request)
        return TaxCalculationResult(
            calculation_id=calculation_id,
            rule_pack_id=self.rules.rule_pack_id,
            tax_year=self.rules.tax_year,
            taxable_salary=money(taxable_salary),
            eligible_employer_nps_deduction=money(eligible_nps),
            house_property_income=money(house_income),
            disallowed_house_property_loss=money(disallowed_house_loss),
            other_regular_income=money(other_regular_income),
            capital_gains=capital.breakdown,
            foreign_tax=foreign_tax,
            regular_taxable_income=money(regular_taxable_income),
            special_rate_taxable_income=money(special_rate_taxable_income),
            total_income=money(total_income),
            slab_tax_before_rebate=money(slab_tax_before_rebate),
            resident_rebate=money(rebate),
            resident_rebate_marginal_relief=money(marginal_relief),
            special_rate_tax=money(special_rate_tax),
            tax_before_surcharge_and_cess=money(tax_before_surcharge),
            surcharge=money(surcharge),
            cess=money(cess),
            total_tax_liability=money(total_tax_liability),
            tax_credits=money(credits),
            net_tax_payable=money(net_tax_payable),
            refund_due=money(refund_due),
            line_items=line_items,
            warnings=warnings,
            professional_review_required=review_required,
            rule_source_ids=[
                source["source_id"] for source in self.rules.raw["authoritative_sources"]
            ],
        )

    def slab_tax(self, taxable_income: Decimal) -> Decimal:
        taxable_income = max(taxable_income, ZERO)
        tax = ZERO
        for slab in self.rules.slabs:
            if taxable_income <= slab.lower:
                break
            upper = slab.upper if slab.upper is not None else taxable_income
            taxable_in_slab = min(taxable_income, upper) - slab.lower
            if taxable_in_slab > 0:
                tax += taxable_in_slab * slab.rate
            if slab.upper is None or taxable_income <= slab.upper:
                break
        return tax

    def _resident_rebate_and_marginal_relief(
        self,
        request: TaxCalculationRequest,
        total_income: Decimal,
        normal_tax: Decimal,
    ) -> tuple[Decimal, Decimal]:
        if request.taxpayer.residential_status != ResidentialStatus.RESIDENT:
            return ZERO, ZERO
        limit = self.rules.decimal("resident_rebate", "total_income_limit")
        maximum_rebate = self.rules.decimal("resident_rebate", "maximum_rebate")
        if total_income <= limit:
            return min(normal_tax, maximum_rebate), ZERO
        excess_income = total_income - limit
        marginal_relief = max(normal_tax - excess_income, ZERO)
        return ZERO, marginal_relief

    def _surcharge(
        self,
        total_income: Decimal,
        normal_tax: Decimal,
        special_tax: Decimal,
    ) -> Decimal:
        rate = ZERO
        for band in self.rules.raw["surcharge"]:
            lower = Decimal(band["over"])
            upper = Decimal(band["up_to"]) if band["up_to"] is not None else None
            if total_income > lower and (upper is None or total_income <= upper):
                rate = Decimal(band["rate"])
                break
        if rate == ZERO:
            return ZERO
        special_cap = self.rules.decimal("special_income_surcharge_cap")
        return normal_tax * rate + special_tax * min(rate, special_cap)

    def _liability_before_credits(
        self,
        request: TaxCalculationRequest,
        regular_taxable_income: Decimal,
        special_rate_taxable_income: Decimal,
        special_rate_tax: Decimal,
    ) -> Decimal:
        total_income = regular_taxable_income + special_rate_taxable_income
        normal_tax = self.slab_tax(regular_taxable_income)
        rebate, marginal_relief = self._resident_rebate_and_marginal_relief(
            request=request,
            total_income=total_income,
            normal_tax=normal_tax,
        )
        normal_after_relief = max(normal_tax - rebate - marginal_relief, ZERO)
        before_surcharge = normal_after_relief + special_rate_tax
        surcharge = self._surcharge(total_income, normal_after_relief, special_rate_tax)
        cess = (before_surcharge + surcharge) * self.rules.decimal("cess_rate")
        return before_surcharge + surcharge + cess

    def _foreign_tax_summary(
        self,
        request: TaxCalculationRequest,
        foreign_ordinary_income: Decimal,
        regular_taxable_income: Decimal,
        special_rate_taxable_income: Decimal,
        special_rate_tax: Decimal,
        capital_foreign_gain: Decimal,
    ) -> ForeignTaxSummary:
        resident = request.taxpayer.residential_status == ResidentialStatus.RESIDENT
        eligible_foreign_tax = ZERO
        foreign_tax_paid = ZERO
        for item in request.foreign_income:
            foreign_tax_paid += item.foreign_tax_paid_inr
            if item.tax_disputed:
                continue
            item_cap = item.treaty_credit_cap_inr
            eligible_foreign_tax += min(
                item.foreign_tax_paid_inr,
                item_cap if item_cap is not None else item.foreign_tax_paid_inr,
            )

        indian_tax_attributable = ZERO
        if resident and foreign_ordinary_income > 0:
            with_foreign = self._liability_before_credits(
                request,
                regular_taxable_income,
                special_rate_taxable_income,
                special_rate_tax,
            )
            without_foreign = self._liability_before_credits(
                request,
                max(regular_taxable_income - foreign_ordinary_income, ZERO),
                special_rate_taxable_income,
                special_rate_tax,
            )
            indian_tax_attributable = max(with_foreign - without_foreign, ZERO)

        allowable = min(eligible_foreign_tax, indian_tax_attributable) if resident else ZERO
        credit_used = (
            allowable if request.tax_credits.claim_estimated_foreign_tax_credit else ZERO
        )
        has_foreign_source_income = foreign_ordinary_income > 0 or capital_foreign_gain != 0
        schedule_fa = resident and request.taxpayer.has_foreign_assets
        schedule_fsi = resident and has_foreign_source_income
        schedule_tr = resident and foreign_tax_paid > 0
        form_67 = resident and allowable > 0
        itr_hint = (
            "ITR-3" if request.taxpayer.has_business_or_professional_income else "ITR-2"
        )
        return ForeignTaxSummary(
            foreign_ordinary_income=money(foreign_ordinary_income),
            foreign_tax_paid=money(foreign_tax_paid),
            estimated_indian_tax_attributable=money(indian_tax_attributable),
            estimated_allowable_credit=money(allowable),
            credit_used=money(credit_used),
            schedule_fa_required=schedule_fa,
            schedule_fsi_required=schedule_fsi,
            schedule_tr_required=schedule_tr,
            form_67_required=form_67,
            itr_form_hint=itr_hint,
        )

    def _calculation_id(self, request: TaxCalculationRequest) -> str:
        payload = {
            "rule_pack_id": self.rules.rule_pack_id,
            "request": request.model_dump(mode="json"),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
        return f"tax-{digest}"
