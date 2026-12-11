"use client";

import {
  type FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  createItem,
  fetchHealth,
  fetchItems,
  type HealthResponse,
  type Item,
} from "@/lib/api";

type HealthState =
  | { kind: "loading" }
  | { kind: "online"; data: HealthResponse; latencyMs: number }
  | { kind: "offline"; message: string };

const PRESET_TAGS = ["金融科技", "AI", "灵感", "英语"];

function parseTagInput(raw: string): string[] {
  return raw
    .split(/[,，、]+/)
    .map((part) => part.trim().replace(/^#+/, "").trim())
    .filter((part, index, list) => part.length > 0 && list.indexOf(part) === index)
    .slice(0, 4);
}

function getItemTags(item: Item): string[] {
  if (item.tags.length > 0) {
    return item.tags;
  }
  return item.tag ? [item.tag] : [];
}

function formatItemTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export default function HomePage() {
  const configuredApiBaseUrl =
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, "") ?? "";
  const apiBaseUrl = configuredApiBaseUrl;

  const [health, setHealth] = useState<HealthState>({ kind: "loading" });
  const [items, setItems] = useState<Item[]>([]);
  const [itemsLoading, setItemsLoading] = useState(true);
  const [itemsError, setItemsError] = useState<string | null>(null);

  const [content, setContent] = useState("");
  const [tag, setTag] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTag, setSelectedTag] = useState<string | null>(null);

  const healthAbortRef = useRef<AbortController | null>(null);
  const itemsAbortRef = useRef<AbortController | null>(null);

  const availableTags = useMemo(() => {
    const counts = new Map<string, { label: string; count: number; order: number }>();
    let order = 0;
    for (const item of items) {
      for (const rawTag of getItemTags(item)) {
        const cleaned = rawTag.trim();
        if (!cleaned) continue;
        const key = cleaned.toLowerCase();
        const existing = counts.get(key);
        if (existing) {
          existing.count += 1;
        } else {
          counts.set(key, { label: cleaned, count: 1, order: order++ });
        }
      }
    }
    return Array.from(counts.values())
      .sort((a, b) => b.count - a.count || a.order - b.order)
      .map((entry) => entry.label);
  }, [items]);

  const normalizedSearchQuery = searchQuery.trim().toLowerCase();
  const hasActiveFilter = Boolean(normalizedSearchQuery || selectedTag);

  const filteredItems = useMemo(() => {
    if (!normalizedSearchQuery && !selectedTag) {
      return items;
    }
    const targetTag = selectedTag?.toLowerCase() ?? null;
    return items.filter((item) => {
      if (targetTag) {
        const itemTags = getItemTags(item).map((t) => t.toLowerCase());
        if (!itemTags.includes(targetTag)) {
          return false;
        }
      }
      if (normalizedSearchQuery) {
        const title = (item.title ?? "").toLowerCase();
        const body = item.content.toLowerCase();
        const summary = (item.summary ?? "").toLowerCase();
        if (
          !title.includes(normalizedSearchQuery) &&
          !body.includes(normalizedSearchQuery) &&
          !summary.includes(normalizedSearchQuery)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [items, normalizedSearchQuery, selectedTag]);

  const handleToggleFilterTag = useCallback((target: string) => {
    setSelectedTag((current) =>
      current && current.toLowerCase() === target.toLowerCase() ? null : target,
    );
  }, []);

  const handleResetFilters = useCallback(() => {
    setSearchQuery("");
    setSelectedTag(null);
  }, []);

  const checkHealth = useCallback(async () => {
    healthAbortRef.current?.abort();
    const controller = new AbortController();
    healthAbortRef.current = controller;

    setHealth({ kind: "loading" });
    const startedAt = performance.now();

    try {
      const data = await fetchHealth(controller.signal);
      if (controller.signal.aborted) return;
      const latencyMs = Math.max(1, Math.round(performance.now() - startedAt));
      setHealth({ kind: "online", data, latencyMs });
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      const message =
        err instanceof Error && err.message
          ? err.message
          : "无法连接到后端服务";
      setHealth({ kind: "offline", message });
    }
  }, []);

  const loadItems = useCallback(async () => {
    itemsAbortRef.current?.abort();
    const controller = new AbortController();
    itemsAbortRef.current = controller;

    setItemsLoading(true);
    setItemsError(null);

    try {
      const data = await fetchItems(20, controller.signal);
      if (controller.signal.aborted) return;
      setItems(data);
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      const message =
        err instanceof Error && err.message ? err.message : "加载记录失败";
      setItemsError(message);
    } finally {
      if (!controller.signal.aborted) {
        setItemsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void checkHealth();
    void loadItems();
    return () => {
      healthAbortRef.current?.abort();
      itemsAbortRef.current?.abort();
    };
  }, [checkHealth, loadItems]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!content.trim()) {
      setSubmitError("请输入正文或链接后再提交");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);

    try {
      const parsedTags = parseTagInput(tag);
      await createItem({
        content,
        tag: parsedTags[0],
        tags: parsedTags.length > 0 ? parsedTags : undefined,
      });
      setContent("");
      setTag("");
      await loadItems();
    } catch (err: unknown) {
      const message =
        err instanceof Error && err.message ? err.message : "提交失败";
      setSubmitError(message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="page-shell">
      <header className="top-bar">
        <div className="brand-row">
          <div className="brand-group">
            <h1 className="brand-title">NORTHSTAR</h1>
            <span className="brand-tagline">Find Your Direction.</span>
          </div>
          <button
            type="button"
            className={`health-chip ${
              health.kind === "online"
                ? "ok"
                : health.kind === "offline"
                  ? "error"
                  : "loading"
            }`}
            onClick={() => void checkHealth()}
            title={`点击重新探活 ${apiBaseUrl}/health`}
            aria-label="刷新后端探活状态"
          >
            <span className="status-dot" aria-hidden="true" />
            {health.kind === "loading" && "探活中"}
            {health.kind === "online" && `在线 ${health.latencyMs}ms`}
            {health.kind === "offline" && "后端离线"}
          </button>
        </div>
        <div className="top-meta-row">
          <span className="stage-badge">M1 · 移动端轻量化闭环</span>
          {health.kind === "online" && (
            <span className="card-subtle">v{health.data.version}</span>
          )}
        </div>
      </header>

      <section className="card" aria-label="快速录入">
        <div className="card-header">
          <h2 className="card-title">快速录入</h2>
          <span className="card-subtle">AI 自动摘要与标签</span>
        </div>

        <form className="capture-form" onSubmit={(e) => void handleSubmit(e)}>
          <label className="sr-only" htmlFor="item-content">
            正文或链接
          </label>
          <textarea
            id="item-content"
            className="field-textarea"
            placeholder="记下想法、金句或原文链接..."
            value={content}
            onChange={(e) => {
              setContent(e.target.value);
              if (submitError) setSubmitError(null);
            }}
            disabled={submitting}
          />

          <label className="sr-only" htmlFor="item-tag">
            标签（可选）
          </label>
          <input
            id="item-tag"
            type="text"
            className="field-input"
            placeholder="标签（可选，逗号分隔；留空由 AI 提炼）"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            disabled={submitting}
          />

          <div className="preset-tags" aria-label="常用标签快捷选择">
            {PRESET_TAGS.map((preset) => {
              const currentTags = parseTagInput(tag);
              const active = currentTags.includes(preset);
              return (
                <button
                  key={preset}
                  type="button"
                  className={`preset-tag-btn${active ? " active" : ""}`}
                  onClick={() => {
                    const next = active
                      ? currentTags.filter((itemTag) => itemTag !== preset)
                      : [...currentTags, preset].slice(0, 4);
                    setTag(next.join("，"));
                  }}
                  disabled={submitting}
                >
                  #{preset}
                </button>
              );
            })}
          </div>

          {submitError && (
            <div className="notice-box error" role="alert">
              {submitError}
            </div>
          )}

          <button
            type="submit"
            className="primary-btn"
            disabled={submitting || !content.trim()}
          >
            {submitting ? "保存并提炼中..." : "存入知识流"}
          </button>
        </form>
      </section>

      <section className="feed-section" aria-live="polite">
        <div className="feed-header">
          <div className="feed-header-left">
            <h2 className="card-title">最近记录</h2>
            <span className="card-subtle">
              {hasActiveFilter
                ? `${filteredItems.length} / ${items.length} 条`
                : `${items.length} 条`}
            </span>
          </div>
          <button
            type="button"
            className="ghost-btn"
            onClick={() => void loadItems()}
            disabled={itemsLoading}
          >
            {itemsLoading ? "刷新中..." : "刷新"}
          </button>
        </div>

        <div className="filter-panel" aria-label="检索与标签筛选">
          <div className="search-field">
            <label className="sr-only" htmlFor="feed-search">
              检索标题、正文或摘要
            </label>
            <input
              id="feed-search"
              type="text"
              enterKeyHint="search"
              className="search-input"
              placeholder="搜索标题、正文或摘要..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            {searchQuery.length > 0 && (
              <button
                type="button"
                className="search-clear-btn"
                onClick={() => setSearchQuery("")}
                aria-label="清空搜索关键词"
              >
                清空
              </button>
            )}
          </div>

          {availableTags.length > 0 && (
            <div
              className="tag-filter-scroll"
              role="group"
              aria-label="按标签筛选"
            >
              {availableTags.map((filterTag) => {
                const active =
                  selectedTag !== null &&
                  selectedTag.toLowerCase() === filterTag.toLowerCase();
                return (
                  <button
                    key={filterTag}
                    type="button"
                    className={`tag-filter-pill${active ? " active" : ""}`}
                    aria-pressed={active}
                    onClick={() => handleToggleFilterTag(filterTag)}
                  >
                    #{filterTag}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {itemsError && (
          <div className="notice-box error" role="alert">
            {itemsError}（请确认 {apiBaseUrl || "同源后端服务"} 已启动）
          </div>
        )}

        {!itemsError && itemsLoading && items.length === 0 && (
          <div className="notice-box subtle">正在加载最近记录...</div>
        )}

        {!itemsError && !itemsLoading && items.length === 0 && (
          <div className="empty-card">
            还没有记录，在上方随手写下第一条想法或链接吧。
          </div>
        )}

        {!itemsError &&
          !itemsLoading &&
          items.length > 0 &&
          filteredItems.length === 0 && (
            <div className="empty-card filter-empty">
              <p className="empty-card-text">
                没有找到符合当前筛选条件的记录
              </p>
              <button
                type="button"
                className="reset-filter-btn"
                onClick={handleResetFilters}
              >
                重置筛选
              </button>
            </div>
          )}

        {filteredItems.length > 0 && (
          <ul className="item-list">
            {filteredItems.map((item) => {
              const displayTags = getItemTags(item);
              return (
                <li key={item.id} className="item-card">
                  {item.title && <h3 className="item-title">{item.title}</h3>}
                  {item.summary && (
                    <p className="item-summary">
                      <span className="item-summary-label">摘要</span>
                      {item.summary}
                    </p>
                  )}
                  <p className="item-content">{item.content}</p>
                  <div className="item-footer">
                    {displayTags.length > 0 && (
                      <div className="item-tags">
                        {displayTags.map((t) => {
                          const isSelected =
                            selectedTag !== null &&
                            selectedTag.toLowerCase() === t.toLowerCase();
                          return (
                            <button
                              key={t}
                              type="button"
                              className={`item-tag${isSelected ? " active" : ""}`}
                              aria-pressed={isSelected}
                              onClick={() => handleToggleFilterTag(t)}
                            >
                              #{t}
                            </button>
                          );
                        })}
                      </div>
                    )}
                    <time className="item-time" dateTime={item.created_at}>
                      {formatItemTime(item.created_at)}
                    </time>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </main>
  );
}
