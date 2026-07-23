import type {
  AdviceEnvelope,
  DeterministicAnalysis,
  FundListResponse,
  TaxCalculationInput,
} from "./tax-types";

const MARKET_API =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const TAX_API =
  process.env.NEXT_PUBLIC_TAX_API_BASE_URL ?? "http://127.0.0.1:8011";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (body.detail) detail = JSON.stringify(body.detail);
    } catch {
      // Preserve the HTTP status when an upstream does not return JSON.
    }
    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export async function fetchRegistryFunds(): Promise<FundListResponse> {
  return requestJson<FundListResponse>(`${MARKET_API}/api/v1/funds`);
}

export async function analyseTax(
  taxInput: TaxCalculationInput,
): Promise<DeterministicAnalysis> {
  return requestJson<DeterministicAnalysis>(`${TAX_API}/api/v1/tax/analyse`, {
    method: "POST",
    body: JSON.stringify(taxInput),
  });
}

export async function analyseTaxStrategies(
  taxInput: TaxCalculationInput,
  userInstructions: string,
): Promise<DeterministicAnalysis> {
  return requestJson<DeterministicAnalysis>(`${TAX_API}/api/v1/tax/analyse-strategies`, {
    method: "POST",
    body: JSON.stringify({
      tax_input: taxInput,
      user_instructions: userInstructions || null,
      strategy_preferences: { broad_advice: true },
    }),
  });
}

export async function requestTaxAdvice(
  taxInput: TaxCalculationInput,
  userInstructions: string,
): Promise<AdviceEnvelope> {
  return requestJson<AdviceEnvelope>(`${TAX_API}/api/v1/tax/advise`, {
    method: "POST",
    body: JSON.stringify({
      tax_input: taxInput,
      user_instructions: userInstructions || null,
      strategy_preferences: { broad_advice: true },
    }),
  });
}
