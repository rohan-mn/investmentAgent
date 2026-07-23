from __future__ import annotations

import json
import locale
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .prompts import build_advice_prompt
from .schemas import (
    AUTHORITATIVE_ADVISOR_DISCLAIMER,
    AgentPlanStep,
    AgentRecommendation,
    OpportunityType,
    TaxAdviceRequest,
    TaxAgentAdvice,
)
from .settings import Settings, settings
from .strategy_scenarios import parse_instruction_flags


class HermesTaxAdvisorError(RuntimeError):
    pass


_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])(?:INR\s*|₹\s*)?(\d[\d,]*(?:\.\d+)?)(%)?")


@dataclass(frozen=True)
class HermesExecution:
    profile: str
    stdout: str
    stderr: str
    return_code: int


class HermesTaxAdvisor:
    """Runs a named Hermes profile and validates its output against the tax-agent contract."""

    def __init__(self, config: Settings | None = None) -> None:
        self.config = config or settings

    def advise(self, request: TaxAdviceRequest) -> TaxAgentAdvice:
        prompt = build_advice_prompt(request)
        if len(prompt) > self.config.hermes_max_context_chars:
            raise HermesTaxAdvisorError(
                f"Tax advice context is {len(prompt)} characters, above "
                f"TAX_HERMES_MAX_CONTEXT_CHARS={self.config.hermes_max_context_chars}."
            )
        execution = self._run(prompt)
        if execution.return_code != 0:
            detail = execution.stderr.strip() or execution.stdout.strip() or "unknown Hermes error"
            raise HermesTaxAdvisorError(
                f"Hermes profile query failed ({execution.return_code}): "
                f"{self.config.hermes_profile}: {detail}"
            )
        payload = self._extract_json(execution.stdout)
        # Backwards-compatible defaults let an older profile response remain usable while
        # the repository and Hermes-home SOUL/SKILL overlays are being refreshed.
        payload.setdefault("instruction_response", "")
        payload.setdefault("instruction_conflicts", [])
        payload.setdefault("plan", [])
        payload.setdefault("disclaimer", AUTHORITATIVE_ADVISOR_DISCLAIMER)
        try:
            advice = TaxAgentAdvice.model_validate(payload)
        except ValidationError as exc:
            raise HermesTaxAdvisorError(f"Hermes returned invalid tax-advice JSON: {exc}") from exc
        self._validate_contract(request, advice)
        return advice

    def _run(self, prompt: str) -> HermesExecution:
        try:
            completed = subprocess.run(
                [
                    self.config.hermes_binary,
                    "-p",
                    self.config.hermes_profile,
                    "-z",
                    prompt,
                ],
                check=False,
                capture_output=True,
                text=False,
                timeout=self.config.hermes_timeout_seconds,
            )
        except FileNotFoundError as exc:
            raise HermesTaxAdvisorError(
                f"Hermes binary {self.config.hermes_binary!r} was not found."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise HermesTaxAdvisorError(
                f"Hermes tax advisor exceeded {self.config.hermes_timeout_seconds} seconds."
            ) from exc
        return HermesExecution(
            profile=self.config.hermes_profile,
            stdout=self._decode_process_output(completed.stdout),
            stderr=self._decode_process_output(completed.stderr),
            return_code=completed.returncode,
        )

    @staticmethod
    def _decode_process_output(value: bytes | str | None) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            fallback = locale.getpreferredencoding(False) or "utf-8"
            return value.decode(fallback, errors="replace")

    @staticmethod
    def _canonical_evidence_text(value: str) -> str:
        repaired = value
        markers = ("Ã", "Â", "â", "ð")
        for _ in range(2):
            try:
                candidate = repaired.encode("latin-1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                break
            before = sum(repaired.count(marker) for marker in markers)
            after = sum(candidate.count(marker) for marker in markers)
            if after >= before:
                break
            repaired = candidate

        for damaged, correct in {
            "ÃƒÂ—": " x ",
            "Ã\x97": " x ",
            "Ã—": " x ",
            "×": " x ",
            "✕": " x ",
            "⨉": " x ",
            "â‚¹": " INR ",
            "₹": " INR ",
            "â€“": "-",
            "–": "-",
            "â€”": "-",
            "—": "-",
            "â€™": "'",
            "’": "'",
        }.items():
            repaired = repaired.replace(damaged, correct)
        repaired = unicodedata.normalize("NFKC", repaired)
        return " ".join(repaired.split())

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        stripped = text.strip()
        candidates: list[str] = [stripped]
        fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL)
        candidates.extend(fenced)

        first = stripped.find("{")
        if first >= 0:
            depth = 0
            in_string = False
            escaped = False
            for index in range(first, len(stripped)):
                char = stripped[index]
                if in_string:
                    if escaped:
                        escaped = False
                    elif char == "\\":
                        escaped = True
                    elif char == '"':
                        in_string = False
                    continue
                if char == '"':
                    in_string = True
                elif char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        candidates.append(stripped[first : index + 1])
                        break

        for candidate in candidates:
            try:
                value = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
        raise HermesTaxAdvisorError("Hermes output did not contain a valid JSON object.")

    @staticmethod
    def _validate_contract(request: TaxAdviceRequest, advice: TaxAgentAdvice) -> None:
        if advice.calculation_id != request.calculation.calculation_id:
            raise HermesTaxAdvisorError(
                "Hermes calculation_id does not match the deterministic calculation."
            )
        opportunity_map = {
            opportunity.opportunity_id: opportunity for opportunity in request.opportunities
        }
        allowed = set(opportunity_map)
        returned = [item.opportunity_id for item in advice.recommendations]
        unknown = sorted(set(returned) - allowed)
        if unknown:
            raise HermesTaxAdvisorError(
                f"Hermes returned recommendation IDs not produced by the deterministic engine: {unknown}."
            )
        if len(returned) != len(set(returned)):
            raise HermesTaxAdvisorError("Hermes returned duplicate recommendation IDs.")

        for recommendation in advice.recommendations:
            deterministic_evidence = opportunity_map[recommendation.opportunity_id].calculations
            canonical_to_exact = {
                HermesTaxAdvisor._canonical_evidence_text(item): item
                for item in deterministic_evidence
            }
            canonical_returned = [
                HermesTaxAdvisor._canonical_evidence_text(item)
                for item in recommendation.mathematical_evidence
            ]
            invented_evidence = [
                original
                for original, canonical in zip(
                    recommendation.mathematical_evidence, canonical_returned, strict=True
                )
                if canonical not in canonical_to_exact
            ]
            if invented_evidence:
                raise HermesTaxAdvisorError(
                    "Hermes mathematical evidence was not copied from the deterministic opportunity: "
                    f"{invented_evidence}."
                )
            recommendation.mathematical_evidence = [
                canonical_to_exact[item] for item in canonical_returned
            ]

        HermesTaxAdvisor._ensure_requested_strategy_coverage(request, advice, opportunity_map)

        if not advice.instruction_response.strip():
            advice.instruction_response = (
                "The advice and plan below were prioritised using the user's instructions "
                "within the deterministic tax and evidence constraints."
            )

        if not advice.plan and advice.recommendations:
            advice.plan = [
                AgentPlanStep(
                    sequence=index,
                    opportunity_id=recommendation.opportunity_id,
                    timeframe="Next eligible action window",
                    action=recommendation.action,
                    success_check="Eligibility, records, and the deterministic scenario are verified before execution.",
                    caveats=list(recommendation.caveats),
                )
                for index, recommendation in enumerate(advice.recommendations, start=1)
            ]

        plan_unknown = sorted({item.opportunity_id for item in advice.plan} - allowed)
        if plan_unknown:
            raise HermesTaxAdvisorError(
                f"Hermes returned plan IDs not produced by the deterministic engine: {plan_unknown}."
            )
        sequences = [item.sequence for item in advice.plan]
        if len(sequences) != len(set(sequences)):
            raise HermesTaxAdvisorError("Hermes returned duplicate plan sequence numbers.")
        advice.plan.sort(key=lambda item: item.sequence)

        # The API owns the disclaimer. A model wording variation must never turn a valid
        # deterministic calculation into a 502 response.
        advice.disclaimer = AUTHORITATIVE_ADVISOR_DISCLAIMER

        source_text = json.dumps(request.model_dump(mode="json"), ensure_ascii=False)
        allowed_numbers = HermesTaxAdvisor._number_tokens(source_text)
        prose_parts = [
            advice.instruction_response,
            advice.summary,
            advice.disclaimer,
            *advice.instruction_conflicts,
            *advice.warnings,
            *advice.professional_review_topics,
        ]
        for recommendation in advice.recommendations:
            prose_parts.extend(
                [
                    recommendation.action,
                    recommendation.rationale,
                    *recommendation.mathematical_evidence,
                    *recommendation.caveats,
                ]
            )
        for step in advice.plan:
            prose_parts.extend([step.timeframe, step.action, step.success_check, *step.caveats])
        returned_numbers = HermesTaxAdvisor._number_tokens("\n".join(prose_parts))
        invented_numbers = sorted(returned_numbers - allowed_numbers)
        if invented_numbers:
            raise HermesTaxAdvisorError(
                f"Hermes introduced numeric claims absent from deterministic context: {invented_numbers}."
            )

    @staticmethod
    def _ensure_requested_strategy_coverage(
        request: TaxAdviceRequest,
        advice: TaxAgentAdvice,
        opportunity_map: dict[str, Any],
    ) -> None:
        """Do not silently drop deterministic high-risk scenarios explicitly requested by the user.

        Hermes remains responsible for the narrative and ordering. If an older profile omits a
        requested leveraged-property card, the API adds a conservative deterministic fallback
        rather than returning a misleadingly narrow answer.
        """
        flags = parse_instruction_flags(request.user_instructions)
        if not (flags.wants_property and flags.allow_debt):
            return
        returned = {item.opportunity_id for item in advice.recommendations}
        for opportunity in request.opportunities:
            if opportunity.opportunity_type != OpportunityType.LEVERAGED_PROPERTY:
                continue
            if opportunity.opportunity_id in returned:
                continue
            advice.recommendations.append(
                AgentRecommendation(
                    opportunity_id=opportunity.opportunity_id,
                    priority="medium",
                    stance=opportunity.default_stance,
                    action=opportunity.action,
                    rationale=(
                        "This high-risk debt-backed scenario was explicitly requested. It is included "
                        "for comparison, while its deterministic cash-flow and tax result determine "
                        "whether the appropriate stance is to consider, review, or avoid it."
                    ),
                    mathematical_evidence=list(opportunity.calculations),
                    caveats=list(opportunity.caveats),
                )
            )
            returned.add(opportunity.opportunity_id)


    @staticmethod
    def _number_tokens(text: str) -> set[str]:
        from decimal import Decimal, InvalidOperation

        tokens: set[str] = set()
        for raw, percent in _NUMBER_RE.findall(text):
            cleaned = raw.replace(",", "")
            try:
                normalized = format(Decimal(cleaned).normalize(), "f")
            except InvalidOperation:
                normalized = cleaned
            tokens.add(f"{normalized}%" if percent else normalized)
        return tokens
