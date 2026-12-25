// What Flask answers.

export interface Business {
  id: number;
  name: string;
  is_synthetic: boolean;
  role: "owner" | "manager" | "staff";
}

export interface MyBusiness extends Business {
  permissions: string[];
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`The server answered ${status}.`);
    this.status = status;
  }
}

async function load<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    signal: signal ?? null,
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    throw new ApiError(response.status);
  }

  return (await response.json()) as T;
}

export async function loadBusinesses(
  signal: AbortSignal,
): Promise<MyBusiness[]> {
  const answer = await load<{ businesses: MyBusiness[] }>(
    "/me/businesses",
    signal,
  );

  return answer.businesses;
}
