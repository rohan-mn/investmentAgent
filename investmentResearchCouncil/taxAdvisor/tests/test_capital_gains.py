from __future__ import annotations

from datetime import date
from decimal import Decimal

from investment_tax_advisor.calculator import TaxCalculator
from investment_tax_advisor.schemas import BroughtForwardLosses, CapitalTransaction


def tx(
    transaction_id: str,
    gain: str,
    *,
    term: str,
    category: str,
    stt_paid: bool = False,
) -> CapitalTransaction:
    gain_value = Decimal(gain)
    cost = Decimal("1000000")
    return CapitalTransaction(
        transaction_id=transaction_id,
        asset_name=transaction_id,
        acquisition_date=(date(2026, 4, 1) if term == "short" else date(2024, 1, 1)),
        sale_date=date(2026, 8, 1),
        term=term,
        tax_category=category,
        sale_consideration=cost + gain_value,
        cost_of_acquisition=cost,
        stt_paid=stt_paid,
    )


def test_equity_stcg_is_taxed_at_twenty_percent_without_87a_rebate(request_factory):
    request = request_factory()
    request.capital_transactions.append(
        tx("equity-short", "100000", term="short", category="equity_111a_112a", stt_paid=True)
    )
    result = TaxCalculator().calculate(request)

    assert result.special_rate_tax == Decimal("20000.00")
    assert result.resident_rebate == Decimal("0.00")
    assert result.total_tax_liability == Decimal("20800.00")


def test_equity_ltcg_uses_annual_exemption(request_factory):
    request = request_factory()
    request.capital_transactions.append(
        tx("equity-long", "200000", term="long", category="equity_111a_112a", stt_paid=True)
    )
    result = TaxCalculator().calculate(request)

    assert result.capital_gains.equity_ltcg_exemption_used == Decimal("125000")
    assert result.capital_gains.taxable_gains_after_setoff["equity_ltcg_12_5"] == Decimal("75000")
    assert result.special_rate_tax == Decimal("9375.00")
    assert result.total_tax_liability == Decimal("9750.00")


def test_short_term_loss_offsets_higher_rate_gain_first(request_factory):
    request = request_factory()
    request.capital_transactions.extend(
        [
            tx("equity-short-gain", "100000", term="short", category="equity_111a_112a", stt_paid=True),
            tx("other-long-gain", "100000", term="long", category="other_ltcg_12_5"),
            tx("short-loss", "-150000", term="short", category="other_stcg_slab"),
        ]
    )
    result = TaxCalculator().calculate(request)

    assert result.capital_gains.taxable_gains_after_setoff["equity_stcg_20"] == Decimal("0")
    assert result.capital_gains.taxable_gains_after_setoff["other_ltcg_12_5"] == Decimal("50000")
    assert result.special_rate_tax == Decimal("6250.00")


def test_long_term_loss_preserves_equity_exemption_when_possible(request_factory):
    request = request_factory()
    request.capital_transactions.extend(
        [
            tx("equity-long-gain", "150000", term="long", category="equity_111a_112a", stt_paid=True),
            tx("other-long-gain", "100000", term="long", category="other_ltcg_12_5"),
        ]
    )
    request.brought_forward_losses = BroughtForwardLosses(long_term_capital_loss=Decimal("100000"))
    result = TaxCalculator().calculate(request)

    assert result.capital_gains.losses_used["long_term_capital_loss"] == Decimal("100000")
    assert result.capital_gains.equity_ltcg_exemption_used == Decimal("125000")
    assert result.capital_gains.taxable_gains_after_setoff["equity_ltcg_12_5"] == Decimal("25000")
