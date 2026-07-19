import type {
  BudgetStatus,
  CouncilHealth,
  CouncilResult,
} from './council-types';

const COUNCIL_API = (
  process.env.NEXT_PUBLIC_COUNCIL_API_BASE_URL ?? 'http://localhost:8010'
).replace(/\/$/, '');

const BACKEND_API = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '');

async function parse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;

    try {
      const body = (await response.json()) as {
        detail?: string;
      };

      if (body.detail) {
        detail = body.detail;
      }
    } catch {
      // Keep the HTTP status when the body is not JSON.
    }

    throw new Error(detail);
  }

  return (await response.json()) as T;
}

export async function getCouncilHealth(): Promise<CouncilHealth> {
  return parse<CouncilHealth>(
    await fetch(`${COUNCIL_API}/health`, {
      cache: 'no-store',
    }),
  );
}

export async function getBackendHealth(): Promise<boolean> {
  const response = await fetch(`${BACKEND_API}/health`, {
    cache: 'no-store',
  });

  return response.ok;
}

export async function getLatestCouncil(): Promise<CouncilResult | null> {
  const response = await fetch(`${COUNCIL_API}/api/v1/council/latest`, {
    cache: 'no-store',
  });

  if (response.status === 404) {
    return null;
  }

  return parse<CouncilResult>(response);
}

export async function getCouncilBudget(): Promise<BudgetStatus> {
  return parse<BudgetStatus>(
    await fetch(`${COUNCIL_API}/api/v1/council/budget`, {
      cache: 'no-store',
    }),
  );
}

export async function refreshCouncil(
  forceLlmRefresh: boolean,
): Promise<CouncilResult> {
  return parse<CouncilResult>(
    await fetch(`${COUNCIL_API}/api/v1/council/refresh`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        force_llm_refresh: forceLlmRefresh,
      }),
    }),
  );
}


export async function retryCouncilAdvisor(
  forceLlmRefresh = false,
): Promise<CouncilResult> {
  return parse<CouncilResult>(
    await fetch(`${COUNCIL_API}/api/v1/council/retry-advisor`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        force_llm_refresh: forceLlmRefresh,
      }),
    }),
  );
}


export async function retryCouncilDebate(
  forceLlmRefresh = false,
): Promise<CouncilResult> {
  return parse<CouncilResult>(
    await fetch(`${COUNCIL_API}/api/v1/council/retry-debate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        force_llm_refresh: forceLlmRefresh,
      }),
    }),
  );
}


export async function recoverCouncilOutputs(): Promise<CouncilResult> {
  return parse<CouncilResult>(
    await fetch(`${COUNCIL_API}/api/v1/council/recover`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({}),
    }),
  );
}
