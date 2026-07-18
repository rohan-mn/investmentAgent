import type {
  Currency,
  FundListResponse,
  HistoryResponse,
  Normalization,
  RangeName,
} from "./types";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) detail = payload.detail;
    } catch {
      // Keep the HTTP status when the body is not JSON.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export async function getFunds(signal?: AbortSignal): Promise<FundListResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/funds`, {
    cache: "no-store",
    signal,
  });
  return parseResponse<FundListResponse>(response);
}

export async function getHistory(args: {
  fundId: string;
  range: RangeName;
  quoteCurrency: Currency;
  normalize: Normalization;
  signal?: AbortSignal;
}): Promise<HistoryResponse> {
  const params = new URLSearchParams({
    range: args.range,
    quote_currency: args.quoteCurrency,
    normalize: args.normalize,
  });
  const response = await fetch(
    `${API_BASE_URL}/api/v1/funds/${encodeURIComponent(args.fundId)}/history?${params.toString()}`,
    { cache: "no-store", signal: args.signal },
  );
  return parseResponse<HistoryResponse>(response);
}

export async function getHealth(signal?: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, { cache: "no-store", signal });
    return response.ok;
  } catch {
    return false;
  }
}
