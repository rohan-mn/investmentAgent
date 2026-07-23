# investmentAgent Tax Advisor

A deterministic Indian individual tax-planning engine plus a schema-constrained Hermes explanation agent.

The service follows the same boundary as the existing investment council:

```text
User inputs
  -> versioned deterministic rule pack
  -> deterministic tax calculation
  -> deterministic planning scenarios
  -> compact validated context
  -> hermes -p tax-savings-advisor -z <prompt>
  -> Pydantic output validation
```

Hermes never calculates tax. It can only rank and explain opportunities produced by Python, and every returned recommendation ID is checked against those deterministic opportunities.

## Scope

Implemented for India Tax Year `2026-27`, default new regime, individual taxpayers.

The planning subset includes:

- Section 202 new-regime slab tax.
- Section 19 salary standard deduction of up to INR 75,000.
- Section 124 eligible employer NPS deduction capped at 14% of basic salary plus eligible DA.
- Interest, dividends, business/professional income and other regular income.
- Self-occupied and let-out house-property planning treatment.
- Realised capital transactions with explicit/effective-dated tax classification.
- Foreign shares with automatic 24-month holding-period classification, foreign dividends/interest, INR conversion evidence, estimated foreign-tax-credit limits and foreign-asset reporting flags.
- Equity STCG at 20%, equity LTCG at 12.5% after the annual INR 1.25 lakh exemption, other LTCG at 12.5%, slab-rate gains and VDA income at 30%.
- STCL/LTCL set-off and modelled carry-forward.
- Section 156 resident rebate and normal-income marginal relief.
- Surcharge headline rates, 4% cess, tax credits, payable/refund.
- Deterministic employer-NPS, LTCG-exemption, tax-loss and loss-preservation opportunities.
- Explicit warnings against assuming a self-occupied home loan or entity formation is automatically tax-saving.

## Broad strategy and risk layer

The v0.3.0 advisor accepts broad UI instructions. A deterministic parser expands matching strategy classes before Hermes runs. Debt/property requests can generate explicit India, Dubai/UAE, and Singapore illustration cards with visible assumptions and deterministic EMI, cash-flow, DSCR, cash-on-cash and India-side tax calculations. These are not live market recommendations.

Every `PlanningOpportunity` contains `risk_level`, `risk_summary`, `strategy_class`, and `default_stance`. The UI renders NO RISK, LOW RISK, MEDIUM RISK, or HIGH RISK at the top of each card. Hermes may prioritise and explain the card, but it cannot lower the deterministic risk classification or invent a tax benefit.

## Deliberate limitations

This is not an ITR preparation or filing engine. It estimates foreign-tax-credit eligibility only for explicitly entered foreign ordinary income and withholding; it does not resolve treaty residency, disputed tax, foreign capital-gain withholding, or final Form 67 filing. It also does not compute old-regime comparisons, agricultural-income rate integration, AMT, ESOP deferral, clubbing, deemed income, section 54-series exemptions, partnership/HUF/company/LLP tax, GST, audit applicability or due dates. Non-residency, complex business income, VDA losses, disputed foreign tax and total income over INR 50 lakh are flagged for professional review.

The `config/instrument_tax_profiles.json` file is deliberately empty. Each fund in the main registry must be assigned an effective-dated tax category only after legal/tax review. Until then, API inputs must supply `tax_category` explicitly.

## Install

From `investmentResearchCouncil/taxAdvisor`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
python scripts/install_hermes_tax_profile.py
```

The installer creates/clones the Hermes profile `tax-savings-advisor`, then installs its `SOUL.md` and `SKILL.md` under the profile-specific Hermes home.

## Run

```bash
uvicorn investment_tax_advisor.api:app --host 127.0.0.1 --port 8011 --reload
```

Or:

```bash
tax-advisor-api
```

## API

```text
GET  /health
GET  /api/v1/tax/rules
GET  /api/v1/tax/instrument-profiles
GET  /api/v1/tax/catalog
POST /api/v1/tax/calculate
POST /api/v1/tax/analyse
POST /api/v1/tax/analyse-strategies
POST /api/v1/tax/advise
```

`/calculate` returns deterministic tax only. `/analyse` adds core deterministic tax opportunities. `/analyse-strategies` also expands the UI instructions into risk-labelled deterministic strategy scenarios without invoking Hermes. `/advise` runs the same expanded deterministic stage and then calls the Hermes profile.

Example deterministic call:

```bash
curl -s http://127.0.0.1:8011/api/v1/tax/analyse \
  -H 'content-type: application/json' \
  --data-binary @examples/sample_request.json
```

Hermes advice call:

```bash
python - <<'PY'
import json
from pathlib import Path
payload = {
    "tax_input": json.loads(Path("examples/sample_request.json").read_text()),
    "user_goal": "Reduce tax without borrowing or reducing emergency liquidity."
}
Path("/tmp/tax-advice-request.json").write_text(json.dumps(payload))
PY
curl -s http://127.0.0.1:8011/api/v1/tax/advise \
  -H 'content-type: application/json' \
  --data-binary @/tmp/tax-advice-request.json
```

## CLI

```bash
tax-calculate examples/sample_request.json
tax-advise examples/sample_request.json --goal "Prioritise low-complexity actions"
```

## Registry integration

A reviewed registry entry has this shape:

```json
{
  "profiles": {
    "fund-id-from-main-registry": [
      {
        "effective_from": "2026-04-01",
        "effective_to": null,
        "tax_category": "equity_111a_112a",
        "requires_stt": true,
        "reviewed_by": "reviewer-name",
        "source_note": "classification evidence"
      }
    ]
  }
}
```

The engine rejects overlapping profiles and rejects an API-supplied category that conflicts with the effective registry profile.

## Frontend integration

The companion frontend patch adds a complete `/tax-planner` workflow to the existing Next.js application and a launcher on the main dashboard. It reads the main fund registry from the existing market-data API, while keeping tax classification independently reviewable.

The page separates:

1. Taxpayer, residency, salary and other income.
2. Current holdings, invested value and unrealised appreciation/depreciation.
3. Realised sales that actually feed capital-gains tax.
4. Foreign dividends/interest, withholding and optional estimated foreign-tax-credit claim.
5. House property, brought-forward losses and taxes already paid.
6. Deterministic calculation trace, opportunities and Hermes recommendations.

US/foreign shares are not treated as Indian STT-paid equity. The engine derives short/long-term treatment from dates, uses a 24-month threshold for foreign shares, excludes them from the Indian equity-LTCG annual exemption, and produces Schedule FA/FSI/TR and Form 67 review flags where applicable. All submitted amounts must already be converted to INR, with the conversion basis retained as evidence.

The browser first calls `/analyse-strategies` with the UI instruction text. It calls `/advise` only for the final recommendation step. If Hermes is unavailable, the deterministic calculation and planning opportunities remain visible.

## Tests

```bash
pytest
```

Tests cover slab boundaries, rebate/marginal relief, NPS deduction, capital-gain rates/exemption, loss set-off, home-loan treatment, risk labels, leveraged property arithmetic, prompt-driven scenario expansion, opportunity IDs and Hermes contract validation.

## Source governance

The active rule pack stores official source references and effective dates. Do not edit old rule packs in place. Add a new version for each tax year or legislative change, add golden tests, and require review before selecting it in production.
