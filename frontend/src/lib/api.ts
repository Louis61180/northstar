export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const base = raw && raw.length > 0 ? raw : DEFAULT_API_BASE_URL;
  return base.replace(/\/+$/, "");
}

export async function fetchHealth(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const url = `${getApiBaseUrl()}/health`;
  const response = await fetch(url, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`HTTP ${response.status} ${response.statusText}`.trim());
  }

  const data = (await response.json()) as Partial<HealthResponse>;
  if (
    typeof data.status !== "string" ||
    typeof data.service !== "string" ||
    typeof data.version !== "string"
  ) {
    throw new Error("后端 /health 返回格式不符合预期");
  }

  return {
    status: data.status,
    service: data.service,
    version: data.version,
  };
}
