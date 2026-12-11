from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture()
def seeded_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    test_db = tmp_path / "test_northstar_filter.db"
    monkeypatch.setenv("NORTHSTAR_DB_PATH", str(test_db))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with TestClient(app) as client:
        samples = [
            {
                "title": "NVIDIA Q4 Earnings",
                "content": "Data center revenue grew rapidly this quarter.",
                "summary": "英伟达数据中心业务维持高速增长。",
                "tags": ["金融科技", "AI"],
            },
            {
                "title": "AI工具效率清单",
                "content": "整理常用开发与写作提效插件。",
                "summary": "个人工作流常用工具汇总。",
                "tags": ["AI工具", "效率"],
            },
            {
                "title": "英语六级阅读复盘",
                "content": "长难句拆解与高频同义替换笔记。",
                "summary": "Focus on CET6 reading speed and vocabulary.",
                "tags": ["英语", "学习"],
            },
            {
                "title": "AI Agent 架构笔记",
                "content": "轻量级 RAG 与工具编排实践总结。",
                "summary": "面向个人知识库的 Agent 编排要点。",
                "tags": ["AI", "架构"],
            },
        ]
        for payload in samples:
            resp = client.post("/api/items", json=payload)
            assert resp.status_code == 201
        yield client


def test_filter_by_q_case_insensitive_across_fields(
    seeded_client: TestClient,
) -> None:
    # Matches title (case-insensitive)
    title_resp = seeded_client.get("/api/items", params={"q": "nvidia"})
    assert title_resp.status_code == 200
    assert [item["title"] for item in title_resp.json()] == ["NVIDIA Q4 Earnings"]

    # Matches content (case-insensitive)
    content_resp = seeded_client.get("/api/items", params={"q": "rag"})
    assert content_resp.status_code == 200
    assert [item["title"] for item in content_resp.json()] == ["AI Agent 架构笔记"]

    # Matches summary (case-insensitive)
    summary_resp = seeded_client.get("/api/items", params={"q": "cet6"})
    assert summary_resp.status_code == 200
    assert [item["title"] for item in summary_resp.json()] == ["英语六级阅读复盘"]


def test_filter_by_tag_exact_and_case_insensitive(
    seeded_client: TestClient,
) -> None:
    resp = seeded_client.get("/api/items", params={"tag": "ai"})
    assert resp.status_code == 200
    titles = [item["title"] for item in resp.json()]
    # Exact match: should include "AI" items, not "AI工具"
    assert titles == ["AI Agent 架构笔记", "NVIDIA Q4 Earnings"]

    hash_resp = seeded_client.get("/api/items", params={"tag": "#金融科技"})
    assert hash_resp.status_code == 200
    assert [item["title"] for item in hash_resp.json()] == ["NVIDIA Q4 Earnings"]


def test_filter_combined_q_and_tag_with_limit(
    seeded_client: TestClient,
) -> None:
    combined = seeded_client.get(
        "/api/items",
        params={"q": "data center", "tag": "AI"},
    )
    assert combined.status_code == 200
    assert [item["title"] for item in combined.json()] == ["NVIDIA Q4 Earnings"]

    limited = seeded_client.get("/api/items", params={"tag": "AI", "limit": 1})
    assert limited.status_code == 200
    assert [item["title"] for item in limited.json()] == ["AI Agent 架构笔记"]

    empty = seeded_client.get(
        "/api/items",
        params={"q": "不存在的关键词", "tag": "AI"},
    )
    assert empty.status_code == 200
    assert empty.json() == []


def test_blank_filter_params_preserve_default_list(
    seeded_client: TestClient,
) -> None:
    baseline = seeded_client.get("/api/items")
    blank = seeded_client.get("/api/items", params={"q": "   ", "tag": "  "})
    assert baseline.status_code == 200
    assert blank.status_code == 200
    assert blank.json() == baseline.json()
    assert len(blank.json()) == 4
