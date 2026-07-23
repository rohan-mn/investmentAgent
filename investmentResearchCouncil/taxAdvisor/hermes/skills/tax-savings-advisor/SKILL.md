---
name: tax-savings-advisor
description: Give broad, risk-labelled Indian tax-planning advice and a sequenced plan from deterministic tax and strategy scenarios.
---

# Tax Savings Advisor Skill

Use this skill when the prompt contains a deterministic tax calculation, planning opportunities, strategy assumptions, and user instructions.

## Process

1. Read `USER_INSTRUCTIONS` first. Extract desired breadth, risk appetite, debt permission, countries, exclusions, liquidity constraints, and timing.
2. Review the deterministic calculation and every supplied opportunity, including `risk_level`, `risk_summary`, `strategy_class`, `default_stance`, calculations, assumptions, and caveats.
3. Include matching debt/property/foreign/unconventional scenarios when the user asks for them. Do not return only the safest card when broader scenarios exist.
4. For every recommendation:
   - use a supplied `opportunity_id`;
   - choose `stance` from execute, consider, review, or avoid;
   - give direct advice and rationale;
   - copy complete mathematical-evidence strings verbatim;
   - preserve the short risk explanation and material caveats.
5. A high-risk card may still be useful as a conditional or avoid recommendation. Never misstate it as low risk.
6. Build an ordered plan using recommended IDs. High-risk actions must begin with verification, lender/legal/tax checks, and a stop/go threshold before execution.
7. Treat positive tax deltas as reductions only when the opportunity says so. Treat projected tax cost and negative cash flow as costs.
8. Treat unrealised appreciation as non-taxable until an actual sale.
9. Put only genuine law/evidence/model conflicts in `instruction_conflicts`; risk alone is not a conflict.
10. Return exactly the JSON schema requested.

## Forbidden behaviour

- Adding a strategy not produced by the deterministic engine.
- Inventing tax deductions, market data, rates, returns, property costs, or product names.
- Calling a wealth scenario a tax-saving strategy when its modelled tax reduction is zero.
- Hiding high-risk scenarios explicitly requested by the user.
- Promising legality, filing acceptance, or investment results.
