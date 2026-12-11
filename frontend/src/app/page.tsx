"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchHealth, getApiBaseUrl, type HealthResponse } from "@/lib/api";

type HealthState =
  | { kind: "loading" }
  | {
      kind: "online";
      data: HealthResponse;
      latencyMs: number;
      checkedAt: string;
    }
  | {
      kind: "offline";
      message: string;
      checkedAt: string;
    };

function formatTime(date: Date): string {
  return date.toLocaleTimeString("zh-CN", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function HomePage() {
  const apiBaseUrl = getApiBaseUrl();
  const [state, setState] = useState<HealthState>({ kind: "loading" });
  const abortRef = useRef<AbortController | null>(null);

  const checkHealth = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ kind: "loading" });
    const startedAt = performance.now();

    try {
      const data = await fetchHealth(controller.signal);
      if (controller.signal.aborted) return;
      const latencyMs = Math.max(1, Math.round(performance.now() - startedAt));
      setState({
        kind: "online",
        data,
        latencyMs,
        checkedAt: formatTime(new Date()),
      });
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      const message =
        err instanceof Error && err.message
          ? err.message
          : "无法连接到后端服务";
      setState({
        kind: "offline",
        message,
        checkedAt: formatTime(new Date()),
      });
    }
  }, []);

  useEffect(() => {
    void checkHealth();
    return () => {
      abortRef.current?.abort();
    };
  }, [checkHealth]);

  const isLoading = state.kind === "loading";

  return (
    <main className="page-shell">
      <header className="top-bar">
        <div className="brand-row">
          <h1 className="brand-title">NORTHSTAR</h1>
          <span className="brand-tagline">Find Your Direction.</span>
        </div>
        <span className="stage-badge">M1 · 移动端轻量化骨架</span>
      </header>

      <section className="card" aria-live="polite">
        <div className="card-header">
          <h2 className="card-title">后端探活状态</h2>
          {state.kind === "loading" && (
            <span className="status-pill loading">
              <span className="status-dot" aria-hidden="true" />
              检测中
            </span>
          )}
          {state.kind === "online" && (
            <span className="status-pill ok">
              <span className="status-dot" aria-hidden="true" />
              在线
            </span>
          )}
          {state.kind === "offline" && (
            <span className="status-pill error">
              <span className="status-dot" aria-hidden="true" />
              离线 / 异常
            </span>
          )}
        </div>

        {state.kind === "loading" && (
          <div className="notice-box loading">
            正在请求 <span className="mono">{apiBaseUrl}/health</span> ...
          </div>
        )}

        {state.kind === "online" && (
          <dl className="meta-list">
            <div className="meta-row">
              <dt className="meta-label">status</dt>
              <dd className="meta-value mono">{state.data.status}</dd>
            </div>
            <div className="meta-row">
              <dt className="meta-label">service</dt>
              <dd className="meta-value mono">{state.data.service}</dd>
            </div>
            <div className="meta-row">
              <dt className="meta-label">version</dt>
              <dd className="meta-value mono">{state.data.version}</dd>
            </div>
            <div className="meta-row">
              <dt className="meta-label">响应耗时</dt>
              <dd className="meta-value">{state.latencyMs} ms</dd>
            </div>
            <div className="meta-row">
              <dt className="meta-label">接口地址</dt>
              <dd className="meta-value mono">{apiBaseUrl}/health</dd>
            </div>
            <div className="meta-row">
              <dt className="meta-label">检测时间</dt>
              <dd className="meta-value">{state.checkedAt}</dd>
            </div>
          </dl>
        )}

        {state.kind === "offline" && (
          <div className="notice-box error">
            <div>连接失败：{state.message}</div>
            <div className="error-hint">
              目标地址：<span className="mono">{apiBaseUrl}/health</span>（
              {state.checkedAt}）
            </div>
            <div className="error-hint">
              请确认 FastAPI 服务已启动，或检查{" "}
              <span className="mono">NEXT_PUBLIC_API_BASE_URL</span> 配置。
            </div>
          </div>
        )}

        <button
          type="button"
          className="refresh-btn"
          onClick={() => void checkHealth()}
          disabled={isLoading}
        >
          {isLoading ? "探活中..." : "刷新探活"}
        </button>
      </section>

      <section className="card">
        <div className="card-header">
          <h2 className="card-title">当前骨架说明</h2>
        </div>
        <p className="footnote">
          本页采用 390px 优先的单列轻量化布局，支持手机浏览器“添加到主屏幕”
          （PWA Manifest）。后续视觉色板与字体定稿后，将按《Northstar
          视觉规则》统一替换样式变量。
        </p>
      </section>
    </main>
  );
}
