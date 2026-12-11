from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from integrations.qqbot_capture import (
    DEFAULT_API_URL,
    handle_qq_message,
    parse_capture_command,
)


@pytest.fixture()
def auth_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    test_db = tmp_path / "test_auth.db"
    monkeypatch.setenv("NORTHSTAR_DB_PATH", str(test_db))
    monkeypatch.delenv("NORTHSTAR_API_TOKEN", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with TestClient(app) as client:
        yield client


def test_post_item_without_configured_token_allows_anonymous(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NORTHSTAR_API_TOKEN", "   ")
    resp = auth_client.post(
        "/api/items",
        json={"title": "免鉴权测试", "content": "本地开发未配置 Token 时直接放行"},
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "免鉴权测试"
    assert auth_client.get("/health").status_code == 200
    assert auth_client.get("/api/items").status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic secret-token"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer wrong-token"},
    ],
)
def test_post_item_rejects_missing_or_invalid_token_when_configured(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
) -> None:
    monkeypatch.setenv("NORTHSTAR_API_TOKEN", "northstar-secret-123")
    resp = auth_client.post(
        "/api/items",
        json={"content": "需要鉴权的写入请求"},
        headers=headers,
    )
    assert resp.status_code == 401
    assert auth_client.get("/health").status_code == 200
    assert auth_client.get("/api/items").status_code == 200


def test_post_item_accepts_valid_bearer_token(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NORTHSTAR_API_TOKEN", "northstar-secret-123")
    resp = auth_client.post(
        "/api/items",
        json={"title": "鉴权写入", "content": "携带正确 Bearer Token 可以成功入库"},
        headers={"Authorization": "Bearer northstar-secret-123"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "鉴权写入"
    assert data["content"] == "携带正确 Bearer Token 可以成功入库"


def test_qqbot_parse_command_variants() -> None:
    assert parse_capture_command("今天天气不错") is None
    assert parse_capture_command("#记录仪 测试非指令前缀") is None

    with pytest.raises(ValueError):
        parse_capture_command("#记   ")

    single = parse_capture_command("#记 英伟达财报超预期。数据中心继续保持高增速。")
    assert single is not None
    assert single.title == "英伟达财报超预期"
    assert single.content == "英伟达财报超预期。数据中心继续保持高增速。"

    multiline = parse_capture_command(
        "#记 阿里云 8792 部署备忘\n使用 systemd 托管 FastAPI，Nginx 反代 /api/。"
    )
    assert multiline is not None
    assert multiline.title == "阿里云 8792 部署备忘"
    assert multiline.content == "使用 systemd 托管 FastAPI，Nginx 反代 /api/。"


def test_qqbot_handle_message_with_mock_transport_and_auth(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NORTHSTAR_API_TOKEN", "bot-token-xyz")
    monkeypatch.delenv("NORTHSTAR_API_URL", raising=False)

    captured_requests: list[tuple[str, dict[str, Any], dict[str, str], float]] = []

    def fake_transport(
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        timeout: float,
    ) -> tuple[int, str]:
        captured_requests.append((url, payload, headers, timeout))
        resp = auth_client.post("/api/items", json=payload, headers=headers)
        return resp.status_code, json.dumps(resp.json(), ensure_ascii=False)

    assert handle_qq_message("普通群聊消息", transport=fake_transport) is None
    assert handle_qq_message("#记   ", transport=fake_transport) == (
        "用法：#记 <内容>（支持首行写标题、换行写正文）"
    )

    receipt = handle_qq_message(
        "#记 量化因子复盘\n动量因子在震荡期回撤扩大，需要结合波动率过滤。",
        transport=fake_transport,
    )
    assert receipt is not None
    assert "✅ 已入库 Northstar（#1）" in receipt
    assert "标题：量化因子复盘" in receipt
    assert "摘要：" in receipt
    assert "标签：#" in receipt

    assert len(captured_requests) == 1
    req_url, req_payload, req_headers, _ = captured_requests[0]
    assert req_url == DEFAULT_API_URL
    assert req_headers["Authorization"] == "Bearer bot-token-xyz"
    assert req_payload["title"] == "量化因子复盘"

    unauthorized_reply = handle_qq_message(
        "#记 错误 Token 测试内容",
        api_token="wrong-token",
        transport=fake_transport,
    )
    assert unauthorized_reply is not None
    assert "401" in unauthorized_reply
