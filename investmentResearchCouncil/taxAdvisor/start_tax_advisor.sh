#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
export PYTHONPATH="$SCRIPT_DIR/src:${PYTHONPATH:-}"
echo "Starting Tax Advisor from local source:"
python -c 'import investment_tax_advisor, investment_tax_advisor.api; print("version=" + investment_tax_advisor.__version__); print("loaded_from=" + investment_tax_advisor.api.__file__)'
exec python -m uvicorn investment_tax_advisor.api:app --host 127.0.0.1 --port 8011 --reload
