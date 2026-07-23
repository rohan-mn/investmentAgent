from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from .rules import InstrumentTaxProfileRegistry, TaxRulePack
from .schemas import (
    BroughtForwardLosses,
    CapitalGainBreakdown,
    CapitalTransaction,
    GainTerm,
    TaxCategory,
)


ZERO = Decimal("0")


@dataclass(frozen=True)
class CapitalGainComputation:
    breakdown: CapitalGainBreakdown
    regular_stcg: Decimal
    equity_stcg_20: Decimal
    equity_ltcg_12_5: Decimal
    other_ltcg_12_5: Decimal
    vda_30: Decimal
    warnings: list[str]


class CapitalGainsEngine:
    """Classifies realised transactions and applies deterministic capital-loss set-off."""

    def __init__(
        self,
        rules: TaxRulePack,
        registry: InstrumentTaxProfileRegistry,
        slab_tax: Callable[[Decimal], Decimal],
    ) -> None:
        self.rules = rules
        self.registry = registry
        self.slab_tax = slab_tax

    def calculate(
        self,
        transactions: list[CapitalTransaction],
        brought_forward: BroughtForwardLosses,
        regular_income_before_capital_gains: Decimal,
    ) -> CapitalGainComputation:
        gains = {
            "regular_stcg": ZERO,
            "equity_stcg_20": ZERO,
            "equity_ltcg_12_5": ZERO,
            "other_ltcg_12_5": ZERO,
            "vda_30": ZERO,
        }
        losses = {"short_term": ZERO, "long_term": ZERO, "vda_disallowed": ZERO}
        transaction_results: list[dict[str, object]] = []
        warnings: list[str] = []
        foreign_realised_gain = ZERO

        for transaction in transactions:
            category = self._resolve_category(transaction)
            term = transaction.resolved_term(category)
            gain = transaction.gain_or_loss
            bucket = self._bucket(category, term)
            is_foreign = transaction.country_code != "IN" or category == TaxCategory.FOREIGN_EQUITY

            if is_foreign:
                foreign_realised_gain += gain
                if not transaction.conversion_note:
                    warnings.append(
                        f"Foreign transaction {transaction.transaction_id} is entered in INR but has no "
                        "exchange-rate conversion note. Preserve the applicable SBI TT buying-rate evidence."
                    )

            if category == TaxCategory.VDA_30 and gain < 0:
                losses["vda_disallowed"] += -gain
                warnings.append(
                    f"VDA loss of INR {-gain} in {transaction.transaction_id} was not set off."
                )
            elif gain >= 0:
                gains[bucket] += gain
            elif term == GainTerm.SHORT:
                losses["short_term"] += -gain
            else:
                losses["long_term"] += -gain

            transaction_results.append(
                {
                    "transaction_id": transaction.transaction_id,
                    "fund_id": transaction.fund_id,
                    "asset_name": transaction.asset_name,
                    "tax_category": category.value,
                    "term": term.value,
                    "holding_days": (transaction.sale_date - transaction.acquisition_date).days,
                    "gain_or_loss": gain,
                    "bucket": bucket,
                    "country_code": transaction.country_code,
                    "native_currency": transaction.native_currency,
                    "is_foreign": is_foreign,
                    "classification_basis": transaction.classification_basis
                    or ("instrument_tax_profile_registry" if transaction.fund_id else "explicit_input"),
                }
            )

        available_ltcl = losses["long_term"] + brought_forward.long_term_capital_loss
        available_stcl = losses["short_term"] + brought_forward.short_term_capital_loss
        losses_used = {
            "long_term_capital_loss": ZERO,
            "short_term_capital_loss": ZERO,
        }

        # LTCL can only offset LTCG. Offset non-exempt LTCG first to preserve the 112A exemption.
        for bucket in ("other_ltcg_12_5", "equity_ltcg_12_5"):
            used = min(available_ltcl, gains[bucket])
            gains[bucket] -= used
            available_ltcl -= used
            losses_used["long_term_capital_loss"] += used

        # STCL can offset any capital gain. Rank by deterministic estimated tax impact.
        equity_exemption = self.rules.decimal(
            "capital_gains", "equity_111a_112a", "long_term_annual_exemption"
        )
        regular_bucket = gains["regular_stcg"]
        regular_impact = (
            (
                self.slab_tax(regular_income_before_capital_gains + regular_bucket)
                - self.slab_tax(regular_income_before_capital_gains)
            )
            / regular_bucket
            if regular_bucket > 0
            else ZERO
        )
        equity_ltcg_taxable = max(gains["equity_ltcg_12_5"] - equity_exemption, ZERO)
        candidate_rates = {
            "regular_stcg": regular_impact,
            "equity_stcg_20": self.rules.decimal(
                "capital_gains", "equity_111a_112a", "short_term_rate"
            ),
            "other_ltcg_12_5": self.rules.decimal(
                "capital_gains", "other_ltcg_12_5", "long_term_rate"
            ),
            "equity_ltcg_12_5": (
                self.rules.decimal("capital_gains", "equity_111a_112a", "long_term_rate")
                if equity_ltcg_taxable > 0
                else ZERO
            ),
        }
        for bucket in sorted(candidate_rates, key=candidate_rates.get, reverse=True):
            if available_stcl <= 0:
                break
            offsettable = gains[bucket]
            if bucket == "equity_ltcg_12_5":
                offsettable = max(gains[bucket] - equity_exemption, ZERO)
            used = min(available_stcl, offsettable)
            gains[bucket] -= used
            available_stcl -= used
            losses_used["short_term_capital_loss"] += used

        exemption_used = min(gains["equity_ltcg_12_5"], equity_exemption)
        gains["equity_ltcg_12_5"] -= exemption_used

        breakdown = CapitalGainBreakdown(
            realised_gains_before_setoff=self._realised_before_setoff(transaction_results),
            current_year_losses={
                "short_term_capital_loss": losses["short_term"],
                "long_term_capital_loss": losses["long_term"],
                "vda_loss_disallowed": losses["vda_disallowed"],
            },
            losses_used=losses_used,
            taxable_gains_after_setoff=gains,
            losses_carried_forward={
                "short_term_capital_loss": available_stcl,
                "long_term_capital_loss": available_ltcl,
            },
            equity_ltcg_exemption_used=exemption_used,
            foreign_realised_gain=foreign_realised_gain,
            transaction_results=transaction_results,
        )
        return CapitalGainComputation(
            breakdown=breakdown,
            regular_stcg=gains["regular_stcg"],
            equity_stcg_20=gains["equity_stcg_20"],
            equity_ltcg_12_5=gains["equity_ltcg_12_5"],
            other_ltcg_12_5=gains["other_ltcg_12_5"],
            vda_30=gains["vda_30"],
            warnings=warnings,
        )

    def _resolve_category(self, transaction: CapitalTransaction) -> TaxCategory:
        registry_category = None
        if transaction.fund_id:
            registry_category = self.registry.resolve(transaction.fund_id, transaction.sale_date)
        if transaction.tax_category and registry_category and transaction.tax_category != registry_category:
            raise ValueError(
                f"Tax category mismatch for fund_id={transaction.fund_id}: "
                f"input={transaction.tax_category.value}, registry={registry_category.value}."
            )
        category = transaction.tax_category or registry_category
        if category is None:
            raise ValueError(
                f"No tax category for transaction {transaction.transaction_id}. Add an effective-dated "
                "instrument tax profile or provide tax_category explicitly."
            )
        if category == TaxCategory.EQUITY_111A_112A and not transaction.stt_paid:
            raise ValueError(
                f"Transaction {transaction.transaction_id} requires STT for 111A/112A treatment."
            )
        if category == TaxCategory.FOREIGN_EQUITY and transaction.country_code == "IN":
            raise ValueError(
                f"Transaction {transaction.transaction_id} is foreign equity but country_code is IN."
            )
        return category

    @staticmethod
    def _bucket(category: TaxCategory, term: GainTerm) -> str:
        if category == TaxCategory.VDA_30:
            return "vda_30"
        if category == TaxCategory.EQUITY_111A_112A:
            return "equity_stcg_20" if term == GainTerm.SHORT else "equity_ltcg_12_5"
        if category in {TaxCategory.OTHER_LTCG_12_5, TaxCategory.FOREIGN_EQUITY} and term == GainTerm.LONG:
            return "other_ltcg_12_5"
        return "regular_stcg"

    @staticmethod
    def _realised_before_setoff(
        transaction_results: list[dict[str, object]],
    ) -> dict[str, Decimal]:
        totals = {
            "regular_stcg": ZERO,
            "equity_stcg_20": ZERO,
            "equity_ltcg_12_5": ZERO,
            "other_ltcg_12_5": ZERO,
            "vda_30": ZERO,
        }
        for item in transaction_results:
            gain = Decimal(str(item["gain_or_loss"]))
            if gain > 0:
                totals[str(item["bucket"])] += gain
        return totals
