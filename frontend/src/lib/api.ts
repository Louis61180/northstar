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
  summary: string | null;
  tags: string[];
  created_at: string;
}

export interface CreateItemInput {
  title?: string;
  content: string;
  tag?: string;
  summary?: string;
  tags?: string[];
}

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (raw && raw.length > 0) {
    return raw.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    return "";
  }
  return DEFAULT_API_BASE_URL;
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

function normalizeItem(raw: Item): Item {
  const tags = Array.isArray(raw.tags)
    ? raw.tags.filter((t): t is string => typeof t === "string" && t.trim().length > 0)
    : raw.tag
      ? [raw.tag]
      : [];
  return {
    ...raw,
    summary: typeof raw.summary === "string" && raw.summary.trim() ? raw.summary : null,
    tags,
  };
}

export interface FetchItemsFilters {
  q?: string;
  tag?: string;
}

export async function fetchItems(
  limit = 20,
  signal?: AbortSignal,
  filters?: FetchItemsFilters,
): Promise<Item[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  const q = filters?.q?.trim();
  const tag = filters?.tag?.trim();
  if (q) {
    params.set("q", q);
  }
  if (tag) {
    params.set("tag", tag);
  }

  const url = `${getApiBaseUrl()}/api/items?${params.toString()}`;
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

  return (data as Item[]).map(normalizeItem);
}

export async function createItem(input: CreateItemInput): Promise<Item> {
  const url = `${getApiBaseUrl()}/api/items`;
  const normalizedTags = input.tags
    ?.map((t) => t.trim())
    .filter((t) => t.length > 0);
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
      summary: input.summary?.trim() || undefined,
      tags: normalizedTags && normalizedTags.length > 0 ? normalizedTags : undefined,
    }),
  });

  if (!response.ok) {
    if (response.status === 422) {
      throw new Error("正文不能为空");
    }
    throw new Error(`提交失败（HTTP ${response.status}）`);
  }

  return normalizeItem((await response.json()) as Item);
}
