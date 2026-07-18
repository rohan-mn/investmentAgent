import re
from difflib import SequenceMatcher
from typing import Any

import httpx
import pandas as pd

from app.exceptions import ProviderError
from app.models import FundRegistryItem, MFAPISearchResult
from app.providers.yahoo import CANONICAL_COLUMNS


_RESOLUTION_CACHE: dict[str, MFAPISearchResult] = {}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _read_scheme_fields(item: dict[str, Any]) -> tuple[str | None, str | None]:
    code = item.get("schemeCode") or item.get("scheme_code")
    name = item.get("schemeName") or item.get("scheme_name")
    return (str(code) if code is not None else None, str(name) if name else None)


def choose_scheme(
    entry: FundRegistryItem,
    results: list[dict[str, Any]],
) -> MFAPISearchResult:
    if not results:
        raise ProviderError(
            f"MFAPI found no scheme matching {entry.search_query!r}."
        )

    target = _normalize(entry.name)
    required = [_normalize(term) for term in entry.required_search_terms]
    excluded = [_normalize(term) for term in entry.excluded_search_terms]

    scored: list[tuple[float, str, str, dict[str, Any]]] = []
    for item in results:
        code, name = _read_scheme_fields(item)
        if not code or not name:
            continue
        normalized_name = _normalize(name)

        if any(term not in normalized_name for term in required):
            continue
        if any(term in normalized_name for term in excluded):
            continue

        similarity = SequenceMatcher(None, target, normalized_name).ratio()
        token_overlap = len(set(target.split()) & set(normalized_name.split()))
        score = similarity + token_overlap * 0.02
        scored.append((score, code, name, item))

    if not scored:
        samples = [
            _read_scheme_fields(item)[1]
            for item in results[:8]
            if _read_scheme_fields(item)[1]
        ]
        raise ProviderError(
            "MFAPI returned schemes, but none matched the Direct Growth rules for "
            f"{entry.name}. Candidates: {samples}"
        )

    scored.sort(key=lambda row: row[0], reverse=True)
    _, code, name, raw = scored[0]
    return MFAPISearchResult(scheme_code=code, scheme_name=name, raw=raw)


async def search_mfapi(
    client: httpx.AsyncClient,
    base_url: str,
    query: str,
) -> list[dict[str, Any]]:
    try:
        response = await client.get(f"{base_url}/mf/search", params={"q": query})
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderError(f"MFAPI search failed for {query!r}: {exc}") from exc

    if not isinstance(payload, list):
        raise ProviderError("MFAPI search returned an unexpected response shape.")
    return payload


async def resolve_mfapi_scheme(
    client: httpx.AsyncClient,
    base_url: str,
    entry: FundRegistryItem,
) -> MFAPISearchResult:
    cached = _RESOLUTION_CACHE.get(entry.id)
    if cached is not None:
        return cached

    if entry.source_id:
        result = MFAPISearchResult(
            scheme_code=entry.source_id,
            scheme_name=entry.name,
        )
    else:
        if not entry.search_query:
            raise ProviderError(f"No MFAPI search query configured for {entry.id}.")
        candidates = await search_mfapi(client, base_url, entry.search_query)
        result = choose_scheme(entry, candidates)

    _RESOLUTION_CACHE[entry.id] = result
    return result


async def fetch_mfapi_history(
    client: httpx.AsyncClient,
    base_url: str,
    scheme_code: str,
    start_date: str,
    end_date: str,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        response = await client.get(
            f"{base_url}/mf/{scheme_code}",
            params={"startDate": start_date, "endDate": end_date},
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderError(
            f"MFAPI history failed for scheme {scheme_code}: {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise ProviderError("MFAPI history returned an unexpected response shape.")

    rows = payload.get("data") or []
    raw = pd.DataFrame(rows)
    if raw.empty or "date" not in raw or "nav" not in raw:
        raise ProviderError(f"MFAPI returned no NAV history for {scheme_code}.")

    parsed_dates = pd.to_datetime(
        raw["date"],
        format="%d-%m-%Y",
        errors="coerce",
    )

    frame = pd.DataFrame()
    frame["timestamp"] = (
        parsed_dates.dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
    )
    for column in ["open", "high", "low", "close", "adjusted_close"]:
        frame[column] = pd.NA
    frame["nav"] = pd.to_numeric(raw["nav"], errors="coerce")
    frame["volume"] = pd.NA
    frame["distribution"] = pd.NA
    frame["value_native"] = frame["nav"]
    frame["source"] = "mfapi"

    frame = frame.dropna(subset=["timestamp", "value_native"])
    if frame.empty:
        raise ProviderError(f"MFAPI returned no usable NAV rows for {scheme_code}.")

    return (
        frame[CANONICAL_COLUMNS].sort_values("timestamp").reset_index(drop=True),
        payload.get("meta") or {},
    )
