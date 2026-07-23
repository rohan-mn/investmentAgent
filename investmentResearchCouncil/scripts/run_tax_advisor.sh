#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT/investmentResearchCouncil/taxAdvisor"
exec uvicorn investment_tax_advisor.api:app --host 127.0.0.1 --port 8011 --reload
