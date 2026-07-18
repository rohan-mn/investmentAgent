# Unified Funds API

FastAPI backend exposing a uniform response schema for the requested US ETFs,
Indian ETFs, Indian mutual funds, international feeder funds, gold/silver
products, an informational SGB slot, and liquid funds.

## Included instruments

Internal IDs:

- `qqq`, `voo`, `ivv`, `spy`, `smh`, `ibit`, `fbtc`
- `uti-nifty-50-index`, `bankbees`, `zerodha-nifty-largemidcap-250`
- `motilal-nifty-smallcap-250`, `parag-parikh-flexi-cap`, `quant-active`
- `mon100`, `motilal-sp500-index`, `mafang`, `navi-us-total-market-fof`
- `sgb-selected-tranche`, `goldbees`, `sbi-gold-fund`, `hdfc-silver-etf`
- `icici-prudential-liquid`, `aditya-birla-sun-life-liquid`, `hdfc-liquid`

The registry is in `app/registry.py`.

## Install and run

From your project root:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

- Swagger UI: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

Docker:

```bash
cp .env.example .env
docker compose up --build
```

## Main endpoints

```text
GET /api/v1/funds
GET /api/v1/funds/{fund_id}
GET /api/v1/funds/{fund_id}/history
GET /api/v1/compare
GET /api/v1/providers/mfapi/search?q=...
```

Examples:

```text
/api/v1/funds/qqq/history?range=5y&quote_currency=INR&normalize=base100
/api/v1/funds/parag-parikh-flexi-cap/history?range=10y&quote_currency=INR
/api/v1/compare?ids=qqq,parag-parikh-flexi-cap,goldbees&range=3y&quote_currency=INR&normalize=base100
```

Supported ranges:

```text
1d, 5d, 1m, 3m, 6m, 1y, 3y, 5y, 10y, max
```

Supported currencies:

```text
INR, USD
```

Supported normalizations:

```text
none, base100
```

## Data behavior

- Yahoo instruments expose OHLCV where Yahoo supplies it.
- MFAPI instruments expose daily NAV; OHLCV fields remain `null`.
- `value_native` is the canonical native-currency plotting/calculation field.
- `value_quote` is converted to the requested quote currency.
- `normalized_value` is populated only for `normalize=base100`.
- Indian international funds already publish INR NAV/price. They are not
  multiplied by USD/INR unless the client explicitly requests USD output.
- Metrics are computed from `value_quote`.

## MFAPI scheme resolution

Known Direct Growth mutual-fund schemes use reviewed AMFI/MFAPI scheme codes in
`app/registry.py`. This avoids failures caused by inconsistent plan-name ordering,
renamed schemes, and schemes whose AMFI name omits the word `Growth`.

The runtime search resolver remains available for newly added schemes. Inspect:

```text
/api/v1/providers/mfapi/search?q=Parag%20Parikh%20Flexi%20Cap%20Fund
```

Then adjust the search query or matching rules in `app/registry.py`.

## SGB limitation

`Sovereign Gold Bonds` are separate RBI bond tranches, not one generic fund.
The registry keeps an informational `sgb-selected-tranche` record with
`chartable=false`, so the all-funds UI does not report it as a provider failure.
Use `goldbees` for a generic gold-price chart. Enable an SGB only after choosing
an exact tranche and adding a source that supports that symbol. Price-only
history still would not include coupon cash flows.

## Production notes

- The built-in cache is per-process. Use Redis for multiple workers/replicas.
- Add PostgreSQL ingestion if you need reproducibility and fewer upstream calls.
- Add rate limiting and authentication before exposing this publicly.
- Validate Yahoo/MFAPI usage and redistribution terms for your intended
  commercial use. yfinance describes itself as a research/educational wrapper.
