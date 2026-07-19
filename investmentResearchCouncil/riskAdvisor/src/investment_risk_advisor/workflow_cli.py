from __future__ import annotations

import argparse
import asyncio
import json

from investment_risk_advisor.settings import Settings
from investment_risk_advisor.workflow import CouncilWorkflowService


def main() -> None:
    parser = argparse.ArgumentParser(prog='council-workflow')
    parser.add_argument('--force-llm-refresh', action='store_true')
    args = parser.parse_args()
    result = asyncio.run(
        CouncilWorkflowService(Settings.load()).refresh(args.force_llm_refresh)
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
