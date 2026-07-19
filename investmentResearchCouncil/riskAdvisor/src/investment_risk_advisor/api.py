from __future__ import annotations

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from investment_risk_advisor.advisor.service import AdvisorService
from investment_risk_advisor.debate.service import DebateService
from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.llm_budget import budget_status
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.risk_engine.service import RiskEngineService
from investment_risk_advisor.settings import Settings
from investment_risk_advisor.workflow import CouncilWorkflowService


settings = Settings.load()
repository = Repository(settings.db_path)
app = FastAPI(
    title='Investment Research Council Risk, Advisor and Debate API',
    version='3.0.0',
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=False,
    allow_methods=['*'],
    allow_headers=['*'],
)


class RiskRunRequest(BaseModel):
    fund_ids: list[str] | None = None


class RefreshRequest(BaseModel):
    refresh: bool = False


class CouncilRefreshRequest(BaseModel):
    force_llm_refresh: bool = False


@app.get('/health')
async def health() -> dict:
    return {
        'status': 'ok',
        'backend': settings.backend_base_url,
        'analysis_currency': settings.analysis_currency,
        'orchestration_runtime': 'hermes-kanban',
        'kanban_board': settings.hermes_board,
        'advisor_profile': settings.hermes_advisor_profile,
        'debate_profile': settings.hermes_debate_profile,
        'active_model_backend': settings.active_model_backend,
        'active_model': settings.active_model_name,
        'cross_provider_fallbacks': False,
    }


@app.post('/api/v1/risk-engine/run')
async def run_risk(request: RiskRunRequest):
    return await RiskEngineService(settings).run(request.fund_ids)


@app.get('/api/v1/risk-engine/runs/latest')
async def latest_run():
    payload = repository.latest_summary()
    if payload is None:
        raise HTTPException(404, 'No completed risk run exists')
    return payload


@app.get('/api/v1/risk-engine/funds')
async def funds():
    return repository.fund_reports()


@app.get('/api/v1/risk-engine/funds/{fund_id}')
async def fund(fund_id: str):
    payload = repository.fund_report(fund_id)
    if payload is None:
        raise HTTPException(404, f'No risk report exists for {fund_id}')
    return payload


@app.get('/api/v1/risk-engine/comparisons')
async def comparisons():
    payload = repository.comparison()
    if payload is None:
        raise HTTPException(404, 'No comparison report exists')
    return payload


@app.post('/api/v1/advisor/funds/{fund_id}')
async def advise_fund(fund_id: str, request: RefreshRequest):
    try:
        payload, cached = AdvisorService(settings).assess_fund(
            fund_id, refresh=request.refresh
        )
        return {'cached': cached, 'report': payload}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/advisor/council')
async def advise_council(request: RefreshRequest):
    try:
        payload, cached = AdvisorService(settings).assess_registry(
            refresh=request.refresh
        )
        return {'cached': cached, 'report': payload}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/debate/council')
async def debate_council(request: RefreshRequest):
    try:
        payload, cached = DebateService(settings).assess_registry(
            refresh=request.refresh
        )
        return {'cached': cached, 'report': payload}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/council/refresh')
async def refresh_council(request: CouncilRefreshRequest):
    try:
        return await CouncilWorkflowService(settings).refresh(
            request.force_llm_refresh
        )
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get('/api/v1/debate/diagnose')
async def diagnose_debate_transport():
    try:
        service = HermesKanbanCouncil(settings, repository)
        payload = await __import__('asyncio').to_thread(
            service.validate_profiles
        )
        await __import__('asyncio').to_thread(service.ensure_board)
        return {
            'status': 'ok',
            'model_request_consumed': False,
            'runtime': 'hermes-kanban',
            **payload,
        }
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/council/retry-advisor')
async def retry_advisor(request: CouncilRefreshRequest):
    try:
        return await CouncilWorkflowService(settings).retry_advisor(
            request.force_llm_refresh
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/council/retry-debate')
async def retry_debate(request: CouncilRefreshRequest):
    try:
        return await CouncilWorkflowService(settings).retry_debate(
            request.force_llm_refresh
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post('/api/v1/council/recover')
async def recover_council():
    try:
        return await CouncilWorkflowService(settings).recover()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get('/api/v1/council/latest')
async def latest_council():
    payload = CouncilWorkflowService(settings).latest()
    if payload is None:
        raise HTTPException(404, 'No council workflow run exists')
    return payload


@app.get('/api/v1/council/budget')
async def council_budget():
    return budget_status(settings, repository)


@app.get('/api/v1/advisor/reports/latest')
async def advisor_reports(limit: int = 20):
    return repository.latest_advisor_reports(min(max(limit, 1), 100))


def main() -> None:
    uvicorn.run(
        'investment_risk_advisor.api:app',
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == '__main__':
    main()
