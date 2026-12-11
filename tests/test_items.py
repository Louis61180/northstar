from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture()
def items_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    test_db = tmp_path / "test_northstar.db"
    monkeypatch.setenv("NORTHSTAR_DB_PATH", str(test_db))
    with TestClient(app) as client:
        yield client


def test_list_items_empty_initially(items_client: TestClient) -> None:
    response = items_client.get("/api/items")
    assert response.status_code == 200
    assert response.json() == []


def test_create_item_and_list_descending(items_client: TestClient) -> None:
    first_resp = items_client.post(
        "/api/items",
        json={
            "title": " 英伟达财报要点 ",
            "content": "  数据中心营收同比继续高增长  ",
            "tag": " 金融科技 ",
        },
    )
    assert first_resp.status_code == 201
    first = first_resp.json()
    assert isinstance(first["id"], int)
    assert first["title"] == "英伟达财报要点"
    assert first["content"] == "数据中心营收同比继续高增长"
    assert first["tag"] == "金融科技"
    assert first["created_at"].endswith("Z")

    second_resp = items_client.post(
        "/api/items",
        json={"content": "https://example.com/northstar-note", "tag": "灵感"},
    )
    assert second_resp.status_code == 201
    second = second_resp.json()
    assert second["id"] > first["id"]
    assert second["title"] is None
    assert second["tag"] == "灵感"

    list_resp = items_client.get("/api/items")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 2
    assert items[0]["id"] == second["id"]
    assert items[1]["id"] == first["id"]

    limited_resp = items_client.get("/api/items", params={"limit": 1})
    assert limited_resp.status_code == 200
    limited = limited_resp.json()
    assert len(limited) == 1
    assert limited[0]["id"] == second["id"]


@pytest.mark.parametrize("blank_content", ["", "   ", "\n\t  "])
def test_create_item_rejects_blank_content(
    items_client: TestClient,
    blank_content: str,
) -> None:
    response = items_client.post("/api/items", json={"content": blank_content})
    assert response.status_code == 422
