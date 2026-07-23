from __future__ import annotations

from datetime import date
from decimal import Decimal

from investment_tax_advisor.calculator import TaxCalculator
from investment_tax_advisor.opportunities import TaxOpportunityEngine
from investment_tax_advisor.schemas import HouseProperty, InvestmentPosition


def test_nps_opportunity_has_deterministic_tax_delta(request_factory):
    request = request_factory(gross_salary="1800000", basic_salary="900000", employer_nps="50000")
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, result)

    nps = next(item for item in opportunities if item.opportunity_id == "opp-employer-nps-section-124")
    assert nps.amount_required_or_reallocated == Decimal("76000.00")
    assert nps.current_year_tax_delta > 0


def test_home_loan_is_warning_not_savings_claim(request_factory):
    request = request_factory(gross_salary="1800000")
    request.house_properties.append(
        HouseProperty(
            property_id="home",
            kind="self_occupied",
            home_loan_interest=Decimal("200000"),
        )
    )
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, result)

    warning = next(
        item for item in opportunities
        if item.opportunity_id == "opp-no-self-occupied-home-loan-deduction"
    )
    assert warning.current_year_tax_delta == Decimal("0")
    assert "solely" in warning.title.lower()


def test_loss_harvesting_is_created_from_unrealised_position(request_factory):
    request = request_factory(gross_salary="1800000")
    request.unrealised_positions.append(
        InvestmentPosition(
            position_id="loss-1",
            asset_name="Equity loss",
            acquisition_date=date(2026, 4, 1),
            expected_term_on_sale="short",
            tax_category="equity_111a_112a",
            amount_invested=Decimal("300000"),
            current_value=Decimal("250000"),
            stt_expected=True,
        )
    )
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, result)

    loss = next(item for item in opportunities if item.opportunity_id == "opp-tax-loss-harvest-loss-1")
    assert loss.professional_review_required is True
    assert any("Unrealised loss" in calculation for calculation in loss.calculations)


def test_positive_unrealised_holding_is_excluded_but_gets_exit_projection(request_factory):
    request = request_factory(gross_salary="1505870")
    request.unrealised_positions.append(
        InvestmentPosition(
            position_id="mofn100",
            asset_name="Motilal Oswal Nasdaq 100 ETF",
            acquisition_date=date(2025, 4, 1),
            tax_category="other_stcg_slab",
            amount_invested=Decimal("10000"),
            current_value=Decimal("15000"),
            stt_expected=False,
            country_code="IN",
            native_currency="INR",
        )
    )
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, result)

    excluded = next(
        item for item in result.line_items
        if item.line_id == "unrealised-holdings-excluded"
    )
    assert excluded.amount == Decimal("5000.00")
    projection = next(
        item for item in opportunities
        if item.opportunity_id == "opp-unrealised-exit-mofn100"
    )
    assert projection.estimated_future_tax_cost > 0
    assert any("Unrealised gain = INR 5000.00" in line for line in projection.calculations)
    assert any("No capital-gains tax was charged" in warning for warning in result.warnings)
