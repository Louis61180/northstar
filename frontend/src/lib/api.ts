export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

export interface Item {
  id: number;
  title: string | null;
  content: string;
  tag: string | null;
  created_at: string;
}

export interface CreateItemInput {
  title?: string;
  content: string;
  tag?: string;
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

export async function fetchItems(
  limit = 20,
  signal?: AbortSignal,
): Promise<Item[]> {
  const url = `${getApiBaseUrl()}/api/items?limit=${encodeURIComponent(String(limit))}`;
  const response = await fetch(url, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`获取记录失败（HTTP ${response.status}）`);
  }

  const data = (await response.json()) as unknown;
  if (!Array.isArray(data)) {
    throw new Error("后端 /api/items 返回格式不符合预期");
  }

  return data as Item[];
}

export async function createItem(input: CreateItemInput): Promise<Item> {
  const url = `${getApiBaseUrl()}/api/items`;
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({
      title: input.title?.trim() || undefined,
      content: input.content,
      tag: input.tag?.trim() || undefined,
    }),
  });

  if (!response.ok) {
    if (response.status === 422) {
      throw new Error("正文不能为空");
    }
    throw new Error(`提交失败（HTTP ${response.status}）`);
  }

  return (await response.json()) as Item;
}
