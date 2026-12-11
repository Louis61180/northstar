import json
import sqlite3
from pathlib import Path
from typing import Any, Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import ai_enricher


@pytest.fixture()
def m2_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    test_db = tmp_path / "test_m2_northstar.db"
    monkeypatch.setenv("NORTHSTAR_DB_PATH", str(test_db))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with TestClient(app) as client:
        yield client


def _mock_httpx_post(
    monkeypatch: pytest.MonkeyPatch,
    handler: Any,
) -> None:
    class _DummyClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_DummyClient":
            return self

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

        def post(self, url: str, *args: Any, **kwargs: Any) -> Any:
            return handler(url, *args, **kwargs)

    monkeypatch.setattr(ai_enricher.httpx, "Client", _DummyClient)


def test_post_item_enriches_summary_and_tags_from_deepseek(
    m2_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat")

    long_summary = "这是一条非常长的核心摘要内容" * 8

    def fake_post(url: str, **kwargs: Any) -> httpx.Response:
        assert url.endswith("/chat/completions")
        assert kwargs["json"]["model"] == "deepseek-chat"
        content = json.dumps(
            {
                "summary": f"  {long_summary}  ",
                "tags": [" #AI ", "金融科技", "ai", "", "   ", "财报", "算力", "多余标签"],
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", url),
        )

    _mock_httpx_post(monkeypatch, fake_post)

    resp = m2_client.post(
        "/api/items",
        json={
            "title": "英伟达季度纪要",
            "content": "数据中心业务与 AI 推理需求持续扩张。",
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["summary"] is not None
    assert len(created["summary"]) <= 80
    assert created["summary"].endswith("…")
    assert created["tags"] == ["AI", "金融科技", "财报", "算力"]
    assert created["tag"] == "AI"

    listed = m2_client.get("/api/items").json()
    assert len(listed) == 1
    assert listed[0]["summary"] == created["summary"]
    assert listed[0]["tags"] == ["AI", "金融科技", "财报", "算力"]


def test_post_item_degrades_gracefully_without_api_key(
    m2_client: TestClient,
) -> None:
    resp = m2_client.post(
        "/api/items",
        json={"content": "没有配置 DeepSeek API Key 也能正常保存。"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["content"] == "没有配置 DeepSeek API Key 也能正常保存。"
    assert data["summary"] is None
    assert data["tags"] == []
    assert data["tag"] is None


def test_post_item_degrades_gracefully_on_timeout(
    m2_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def fake_timeout(url: str, **kwargs: Any) -> httpx.Response:
        raise httpx.ReadTimeout("request timed out")

    _mock_httpx_post(monkeypatch, fake_timeout)

    resp = m2_client.post(
        "/api/items",
        json={"content": "请求超时时的降级测试", "tag": "复盘"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["summary"] is None
    assert data["tag"] == "复盘"
    assert data["tags"] == ["复盘"]


def test_post_item_degrades_gracefully_on_invalid_json_output(
    m2_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def fake_invalid_json(url: str, **kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "这不是合法的 JSON 输出"}}]},
            request=httpx.Request("POST", url),
        )

    _mock_httpx_post(monkeypatch, fake_invalid_json)

    resp = m2_client.post(
        "/api/items",
        json={"content": "模型输出异常时的降级测试"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["summary"] is None
    assert data["tags"] == []


def test_post_item_preserves_manual_summary_and_merges_tags(
    m2_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    called = {"count": 0}

    def fake_post(url: str, **kwargs: Any) -> httpx.Response:
        called["count"] += 1
        content = json.dumps(
            {
                "summary": "AI 生成的摘要",
                "tags": ["金融科技", "AI", "宏观", "研报"],
            },
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", url),
        )

    _mock_httpx_post(monkeypatch, fake_post)

    # 仅传人工 tags：优先保留人工 tags 并合并 AI tags，采纳 AI summary
    resp1 = m2_client.post(
        "/api/items",
        json={
            "content": "金融科技与大模型结合趋势",
            "tags": ["手工标签", "金融科技"],
        },
    )
    assert resp1.status_code == 201
    item1 = resp1.json()
    assert item1["summary"] == "AI 生成的摘要"
    assert item1["tags"] == ["手工标签", "金融科技", "AI", "宏观"]
    assert called["count"] == 1

    # 同时传人工 summary 和 tags：完全保留人工值且不重复请求外部 API
    resp2 = m2_client.post(
        "/api/items",
        json={
            "content": "完全由人工指定摘要与标签",
            "summary": "  人工自定义摘要  ",
            "tags": ["自定义1", "自定义2"],
        },
    )
    assert resp2.status_code == 201
    item2 = resp2.json()
    assert item2["summary"] == "人工自定义摘要"
    assert item2["tags"] == ["自定义1", "自定义2"]
    assert called["count"] == 1


def test_legacy_sqlite_schema_migrates_seamlessly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_db = tmp_path / "legacy_northstar.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                content TEXT NOT NULL,
                tag TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO items (title, content, tag, created_at)
            VALUES (?, ?, ?, ?)
            """,
            ("旧数据", "M1-03 遗留记录", "金融科技", "2026-12-11T10:00:00.000000Z"),
        )
        conn.commit()

    monkeypatch.setenv("NORTHSTAR_DB_PATH", str(legacy_db))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with TestClient(app) as client:
        items = client.get("/api/items").json()
        assert len(items) == 1
        assert items[0]["title"] == "旧数据"
        assert items[0]["summary"] is None
        assert items[0]["tag"] == "金融科技"
        assert items[0]["tags"] == ["金融科技"]
