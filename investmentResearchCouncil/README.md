# Investment Research Council — News Finder

This folder is the first council component. It assumes the user is interested in
**every instrument returned by the existing backend registry**.

The News Finder:

1. Reads `GET /api/v1/funds`.
2. Builds fund, ticker, issuer and benchmark search plans.
3. Discovers recent articles through GDELT and configured RSS feeds.
4. Rejects domains outside the trusted-source allow-list.
5. Extracts article text.
6. Uses only zero-priced OpenRouter models.
7. Tries free models in descending parameter-count order, with local health and
   throughput as tie-breakers.
8. Stores source text, provenance, fund links, claims and model metadata in SQLite.
9. Produces evidence for later council agents; it does **not** give investment advice.

## Important model-routing limitation

OpenRouter's model catalogue does not expose a universal parameter-count field.
`config/model_parameter_overrides.json` is therefore authoritative when populated.
For models not in that file, the router attempts to parse parameter size from the
model slug/name/description. Unknown-size models remain eligible, but are placed
after known-size models.

## Install

From the repository root:

```bash
cd investmentResearchCouncil
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
mkdir -p data
```

Start the existing backend separately:

```bash
cd ../backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Check the dynamically discovered free-model order

```bash
council-news models
```

Add exact parameter counts for important models to:

```text
config/model_parameter_overrides.json
```

Example:

```json
{
  "vendor/model-name:free": 123.0
}
```

The value is total parameter count in billions.

## Run one research cycle

```bash
council-news run
```

Useful options:

```bash
council-news run --lookback-hours 48 --max-articles 25
council-news latest --limit 20
```

## Hermes profile

Create a dedicated profile:

```bash
hermes profile create news-researcher --clone
hermes profile describe news-researcher \
  --text "Researches trusted news relevant to every fund in the investmentAgent registry and returns evidence, not investment advice."
```

Configure the profile and all Hermes fallbacks from the current OpenRouter free
catalogue:

```bash
python scripts/configure_hermes_profile.py --profile news-researcher
```

Install the skill into that profile:

```bash
bash scripts/install_hermes_skill.sh news-researcher
```

For an interactive run:

```bash
hermes -p news-researcher chat -q \
  "Use the news-finder skill to run a research cycle and summarize the material findings."
```

## Hermes scheduled collection

The safest scheduled mode is script-only: Hermes schedules the deterministic
pipeline, while the pipeline itself performs the free-model fallback sequence.

```bash
cp scripts/hermes_news_finder.py ~/.hermes/scripts/investment-news-finder.py

hermes -p news-researcher cron create "every 6h" \
  --no-agent \
  --script investment-news-finder.py \
  --deliver local \
  --name "investment-news-finder"
```

Test it immediately:

```bash
hermes -p news-researcher cron list
hermes -p news-researcher cron run <job_id>
```

## Data boundaries

The News Finder writes only to its own SQLite database. It does not modify:

- the fund registry,
- price history,
- future Risk Engine results,
- any portfolio or trade state.

The future Risk Engine should expose read-only results only to the Investment
Advisor and Debate agents, as requested.
