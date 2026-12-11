from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "northstar.db"


def get_db_path(db_path: Path | str | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("NORTHSTAR_DB_PATH", "").strip()
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    resolved = get_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_tags(tags_json: str | None, fallback_tag: str | None) -> list[str]:
    if tags_json:
        try:
            loaded = json.loads(tags_json)
            if isinstance(loaded, list):
                return [str(t).strip() for t in loaded if isinstance(t, str) and t.strip()]
        except json.JSONDecodeError:
            pass
    if fallback_tag and fallback_tag.strip():
        return [fallback_tag.strip()]
    return []


def _row_to_item(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    tags_json = data.pop("tags_json", None)
    data["tags"] = _parse_tags(tags_json, data.get("tag"))
    return data


def init_db(db_path: Path | str | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                content TEXT NOT NULL,
                tag TEXT,
                summary TEXT,
                tags_json TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        existing_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(items)").fetchall()
        }
        if "summary" not in existing_columns:
            conn.execute("ALTER TABLE items ADD COLUMN summary TEXT")
        if "tags_json" not in existing_columns:
            conn.execute("ALTER TABLE items ADD COLUMN tags_json TEXT")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_items_created_at
            ON items (created_at DESC, id DESC)
            """
        )
        conn.commit()


def create_item(
    *,
    content: str,
    title: str | None = None,
    tag: str | None = None,
    summary: str | None = None,
    tags: list[str] | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    created_at = (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )
    tags_list = list(tags) if tags is not None else ([tag] if tag else [])
    tags_json = json.dumps(tags_list, ensure_ascii=False)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO items (title, content, tag, summary, tags_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, content, tag, summary, tags_json, created_at),
        )
        item_id = cursor.lastrowid
        conn.commit()
        row = conn.execute(
            """
            SELECT id, title, content, tag, summary, tags_json, created_at
            FROM items
            WHERE id = ?
            """,
            (item_id,),
        ).fetchone()
    return _row_to_item(row)


def _matches_item_filters(
    item: dict[str, Any],
    *,
    normalized_q: str,
    normalized_tag: str,
) -> bool:
    if normalized_tag:
        item_tags = [t.casefold() for t in item.get("tags", []) if isinstance(t, str)]
        single_tag = item.get("tag")
        if isinstance(single_tag, str) and single_tag.strip():
            item_tags.append(single_tag.strip().casefold())
        if normalized_tag not in item_tags:
            return False

    if normalized_q:
        haystacks = (
            item.get("title") or "",
            item.get("content") or "",
            item.get("summary") or "",
        )
        if not any(normalized_q in str(field).casefold() for field in haystacks):
            return False

    return True


def list_items(
    *,
    limit: int = 20,
    q: str | None = None,
    tag: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    normalized_q = q.strip().casefold() if q else ""
    normalized_tag = tag.strip().lstrip("#").strip().casefold() if tag else ""

    with get_connection(db_path) as conn:
        if not normalized_q and not normalized_tag:
            rows = conn.execute(
                """
                SELECT id, title, content, tag, summary, tags_json, created_at
                FROM items
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [_row_to_item(row) for row in rows]

        cursor = conn.execute(
            """
            SELECT id, title, content, tag, summary, tags_json, created_at
            FROM items
            ORDER BY created_at DESC, id DESC
            """
        )
        matched: list[dict[str, Any]] = []
        for row in cursor:
            item = _row_to_item(row)
            if _matches_item_filters(
                item,
                normalized_q=normalized_q,
                normalized_tag=normalized_tag,
            ):
                matched.append(item)
                if len(matched) >= limit:
                    break
        return matched
