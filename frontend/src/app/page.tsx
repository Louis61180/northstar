"use client";

import {
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  createItem,
  fetchHealth,
  fetchItems,
  getApiBaseUrl,
  type HealthResponse,
  type Item,
} from "@/lib/api";

type HealthState =
  | { kind: "loading" }
  | { kind: "online"; data: HealthResponse; latencyMs: number }
  | { kind: "offline"; message: string };

const PRESET_TAGS = ["金融科技", "AI", "灵感", "英语"];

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
  const apiBaseUrl = getApiBaseUrl();

  const [health, setHealth] = useState<HealthState>({ kind: "loading" });
  const [items, setItems] = useState<Item[]>([]);
  const [itemsLoading, setItemsLoading] = useState(true);
  const [itemsError, setItemsError] = useState<string | null>(null);

  const [content, setContent] = useState("");
  const [tag, setTag] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const healthAbortRef = useRef<AbortController | null>(null);
  const itemsAbortRef = useRef<AbortController | null>(null);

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
      await createItem({ content, tag });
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
          <span className="card-subtle">SQLite 本地持久化</span>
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
            placeholder="标签（可选，如 金融科技 / 灵感）"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            disabled={submitting}
          />

          <div className="preset-tags" aria-label="常用标签快捷选择">
            {PRESET_TAGS.map((preset) => {
              const active = tag.trim() === preset;
              return (
                <button
                  key={preset}
                  type="button"
                  className={`preset-tag-btn${active ? " active" : ""}`}
                  onClick={() => setTag(active ? "" : preset)}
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
            {submitting ? "保存中..." : "存入知识流"}
          </button>
        </form>
      </section>

      <section className="feed-section" aria-live="polite">
        <div className="feed-header">
          <div className="feed-header-left">
            <h2 className="card-title">最近记录</h2>
            <span className="card-subtle">{items.length} 条</span>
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

        {itemsError && (
          <div className="notice-box error" role="alert">
            {itemsError}（请确认 {apiBaseUrl} 已启动）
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

        {items.length > 0 && (
          <ul className="item-list">
            {items.map((item) => (
              <li key={item.id} className="item-card">
                {item.title && <h3 className="item-title">{item.title}</h3>}
                <p className="item-content">{item.content}</p>
                <div className="item-footer">
                  {item.tag && <span className="item-tag">#{item.tag}</span>}
                  <time className="item-time" dateTime={item.created_at}>
                    {formatItemTime(item.created_at)}
                  </time>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
