from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.exceptions import ProviderError
from app.models import (
    CompareResponse,
    Currency,
    FundListResponse,
    HistoryResponse,
    InstrumentInfo,
    IntervalName,
    Market,
    Normalization,
    ProviderName,
    RangeName,
)
from app.registry import FUND_REGISTRY
from app.service import FundDataService


settings = get_settings()
service = FundDataService(settings, FUND_REGISTRY)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await service.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Uniform historical data and analytics for selected US ETFs, Indian ETFs, "
        "Indian mutual funds, gold/silver products, one configurable SGB tranche, "
        "and liquid funds."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "version": settings.app_version}


@app.get(
    f"{settings.api_prefix}/funds",
    response_model=FundListResponse,
    tags=["funds"],
)
async def list_funds(
    market: Market | None = None,
    category: str | None = None,
    provider: ProviderName | None = None,
) -> FundListResponse:
    return service.list_funds(market=market, category=category, provider=provider)


@app.get(
    f"{settings.api_prefix}/funds/{{fund_id}}",
    response_model=InstrumentInfo,
    tags=["funds"],
)
async def get_fund(fund_id: str) -> InstrumentInfo:
    try:
        return service.get_fund(fund_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get(
    f"{settings.api_prefix}/funds/{{fund_id}}/history",
    response_model=HistoryResponse,
    tags=["history"],
)
async def get_history(
    fund_id: str,
    range_name: RangeName = Query(default=RangeName.ONE_YEAR, alias="range"),
    quote_currency: Currency = Currency.INR,
    normalize: Normalization = Normalization.NONE,
    interval: IntervalName = IntervalName.AUTO,
    annual_risk_free_rate: float = Query(default=0.0, ge=-1.0, le=1.0),
) -> HistoryResponse:
    try:
        return await service.history(
            fund_id=fund_id,
            range_name=range_name,
            quote_currency=quote_currency,
            normalization=normalize,
            requested_interval=interval,
            annual_risk_free_rate=annual_risk_free_rate,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get(
    f"{settings.api_prefix}/compare",
    response_model=CompareResponse,
    tags=["analytics"],
)
async def compare_funds(
    ids: str = Query(
        ...,
        description="Comma-separated internal fund IDs, maximum 10.",
        examples=["qqq,parag-parikh-flexi-cap,goldbees"],
    ),
    range_name: RangeName = Query(default=RangeName.ONE_YEAR, alias="range"),
    quote_currency: Currency = Currency.INR,
    normalize: Normalization = Normalization.BASE_100,
    interval: IntervalName = IntervalName.AUTO,
    annual_risk_free_rate: float = Query(default=0.0, ge=-1.0, le=1.0),
) -> CompareResponse:
    fund_ids = [item.strip() for item in ids.split(",") if item.strip()]
    try:
        return await service.compare(
            ids=fund_ids,
            range_name=range_name,
            quote_currency=quote_currency,
            normalization=normalize,
            requested_interval=interval,
            annual_risk_free_rate=annual_risk_free_rate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get(
    f"{settings.api_prefix}/providers/mfapi/search",
    tags=["providers"],
)
async def search_mfapi_schemes(
    q: str = Query(..., min_length=2, max_length=200),
) -> list[dict]:
    """Diagnostic endpoint for checking MFAPI scheme names/codes."""
    try:
        return await service.mfapi_search(q)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
