from __future__ import annotations

from decimal import Decimal

from investment_tax_advisor.calculator import TaxCalculator
from investment_tax_advisor.schemas import HouseProperty


def test_income_at_rebate_limit_has_zero_tax(request_factory):
    request = request_factory(gross_salary="1275000")  # 12 lakh after standard deduction
    result = TaxCalculator().calculate(request)

    assert result.regular_taxable_income == Decimal("1200000.00")
    assert result.slab_tax_before_rebate == Decimal("60000.00")
    assert result.resident_rebate == Decimal("60000.00")
    assert result.total_tax_liability == Decimal("0.00")


def test_87a_marginal_relief_just_above_limit(request_factory):
    request = request_factory(gross_salary="1285000")  # 12.10 lakh after standard deduction
    result = TaxCalculator().calculate(request)

    assert result.slab_tax_before_rebate == Decimal("61500.00")
    assert result.resident_rebate_marginal_relief == Decimal("51500.00")
    assert result.total_tax_liability == Decimal("10400.00")


def test_employer_nps_is_capped_at_fourteen_percent(request_factory):
    request = request_factory(
        gross_salary="1800000",
        basic_salary="900000",
        employer_nps="200000",
    )
    result = TaxCalculator().calculate(request)

    assert result.eligible_employer_nps_deduction == Decimal("126000.00")
    assert result.taxable_salary == Decimal("1599000.00")


def test_self_occupied_interest_is_not_deducted(request_factory):
    request = request_factory(gross_salary="1275000")
    request.house_properties.append(
        HouseProperty(
            property_id="home",
            kind="self_occupied",
            home_loan_interest=Decimal("200000"),
        )
    )
    result = TaxCalculator().calculate(request)

    assert result.regular_taxable_income == Decimal("1200000.00")
    assert result.disallowed_house_property_loss == Decimal("200000.00")
    assert any("Self-occupied" in warning for warning in result.warnings)


def test_slab_tax_at_twenty_four_lakh(request_factory):
    request = request_factory(gross_salary="2475000")
    result = TaxCalculator().calculate(request)

    assert result.regular_taxable_income == Decimal("2400000.00")
    assert result.slab_tax_before_rebate == Decimal("300000.00")
    assert result.total_tax_liability == Decimal("312000.00")
