from __future__ import annotations

from datetime import date
from decimal import Decimal

from investment_tax_advisor.calculator import TaxCalculator
from investment_tax_advisor.opportunities import TaxOpportunityEngine
from investment_tax_advisor.schemas import (
    CapitalTransaction,
    ForeignIncomeItem,
    InvestmentPosition,
)


def foreign_tx(*, acquired: date, gain: str) -> CapitalTransaction:
    cost = Decimal("1000000")
    return CapitalTransaction(
        transaction_id="us-stock-sale",
        asset_name="US listed stock",
        acquisition_date=acquired,
        sale_date=date(2026, 8, 1),
        tax_category="foreign_equity",
        sale_consideration=cost + Decimal(gain),
        cost_of_acquisition=cost,
        country_code="US",
        native_currency="USD",
        conversion_note="INR values translated using documented SBI TT buying rates.",
    )


def test_foreign_share_short_term_gain_is_slab_rate_and_has_no_112a_exemption(request_factory):
    request = request_factory(gross_salary="2475000")
    request.taxpayer.has_foreign_income = True
    request.taxpayer.has_foreign_assets = True
    request.capital_transactions.append(
        foreign_tx(acquired=date(2025, 1, 1), gain="100000")
    )

    result = TaxCalculator().calculate(request)

    row = result.capital_gains.transaction_results[0]
    assert row["term"] == "short"
    assert row["bucket"] == "regular_stcg"
    assert result.capital_gains.equity_ltcg_exemption_used == Decimal("0")
    assert result.regular_taxable_income == Decimal("2500000.00")
    assert result.total_tax_liability == Decimal("343200.00")
    assert result.foreign_tax.schedule_fa_required is True
    assert result.foreign_tax.schedule_fsi_required is True


def test_foreign_share_becomes_long_term_only_after_twenty_four_months(request_factory):
    request = request_factory(gross_salary="2475000")
    request.taxpayer.has_foreign_income = True
    request.taxpayer.has_foreign_assets = True
    request.capital_transactions.append(
        foreign_tx(acquired=date(2024, 1, 1), gain="100000")
    )

    result = TaxCalculator().calculate(request)

    row = result.capital_gains.transaction_results[0]
    assert row["term"] == "long"
    assert row["bucket"] == "other_ltcg_12_5"
    assert result.capital_gains.taxable_gains_after_setoff["other_ltcg_12_5"] == Decimal("100000")
    assert result.capital_gains.equity_ltcg_exemption_used == Decimal("0")
    assert result.special_rate_tax == Decimal("12500.00")


def test_foreign_dividend_credit_is_capped_and_applied_only_when_selected(request_factory):
    request = request_factory(gross_salary="2475000")
    request.taxpayer.has_foreign_income = True
    request.taxpayer.has_foreign_assets = True
    request.foreign_income.append(
        ForeignIncomeItem(
            income_id="us-dividend",
            asset_name="US brokerage dividends",
            country_code="US",
            income_type="dividend",
            gross_income_inr=Decimal("100000"),
            foreign_tax_paid_inr=Decimal("15000"),
            native_currency="USD",
            conversion_note="INR translated using documented SBI TT buying rates.",
        )
    )

    without_claim = TaxCalculator().calculate(request)
    assert without_claim.foreign_tax.estimated_indian_tax_attributable == Decimal("31200.00")
    assert without_claim.foreign_tax.estimated_allowable_credit == Decimal("15000.00")
    assert without_claim.foreign_tax.credit_used == Decimal("0.00")
    assert without_claim.foreign_tax.form_67_required is True

    request.tax_credits.claim_estimated_foreign_tax_credit = True
    with_claim = TaxCalculator().calculate(request)
    assert with_claim.foreign_tax.credit_used == Decimal("15000.00")
    assert with_claim.tax_credits == Decimal("15000.00")
    assert with_claim.net_tax_payable == without_claim.net_tax_payable - Decimal("15000.00")


def test_foreign_opportunities_include_credit_and_disclosure(request_factory):
    request = request_factory(gross_salary="2475000")
    request.taxpayer.has_foreign_income = True
    request.taxpayer.has_foreign_assets = True
    request.foreign_income.append(
        ForeignIncomeItem(
            income_id="us-dividend",
            asset_name="US dividends",
            country_code="US",
            income_type="dividend",
            gross_income_inr=Decimal("100000"),
            foreign_tax_paid_inr=Decimal("15000"),
        )
    )
    request.unrealised_positions.append(
        InvestmentPosition(
            position_id="us-holding",
            asset_name="US holding",
            acquisition_date=date(2024, 1, 1),
            tax_category="foreign_equity",
            amount_invested=Decimal("500000"),
            current_value=Decimal("600000"),
            country_code="US",
            native_currency="USD",
        )
    )

    calculator = TaxCalculator()
    baseline = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, baseline)
    ids = {item.opportunity_id for item in opportunities}

    assert "opp-foreign-tax-credit-form-67" in ids
    assert "opp-foreign-asset-disclosure" in ids
