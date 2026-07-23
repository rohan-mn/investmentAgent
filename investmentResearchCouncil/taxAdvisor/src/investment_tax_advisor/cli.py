from __future__ import annotations

import argparse
import json
from pathlib import Path

from .calculator import TaxCalculator
from .hermes_orchestration import HermesTaxAdvisor
from .opportunities import TaxOpportunityEngine
from .schemas import TaxAdviceRequest, TaxCalculationRequest


def _load_request(path: str) -> TaxCalculationRequest:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return TaxCalculationRequest.model_validate(raw)


def calculate_main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic Indian tax calculation")
    parser.add_argument("input", help="Path to TaxCalculationRequest JSON")
    args = parser.parse_args()
    request = _load_request(args.input)
    result = TaxCalculator().calculate(request)
    print(result.model_dump_json(indent=2))


def advise_main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic tax engine then Hermes advisor")
    parser.add_argument("input", help="Path to TaxCalculationRequest JSON")
    parser.add_argument("--goal", default=None, help="Optional user goal")
    args = parser.parse_args()
    request = _load_request(args.input)
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(request, result)
    advice = HermesTaxAdvisor().advise(
        TaxAdviceRequest(calculation=result, opportunities=opportunities, user_goal=args.goal)
    )
    print(
        json.dumps(
            {
                "calculation": result.model_dump(mode="json"),
                "opportunities": [item.model_dump(mode="json") for item in opportunities],
                "advice": advice.model_dump(mode="json"),
            },
            indent=2,
        )
    )
