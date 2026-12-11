from __future__ import annotations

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


def init_db(db_path: Path | str | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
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
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    created_at = (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO items (title, content, tag, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (title, content, tag, created_at),
        )
        item_id = cursor.lastrowid
        conn.commit()
        row = conn.execute(
            "SELECT id, title, content, tag, created_at FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
    return dict(row)


def list_items(
    *,
    limit: int = 20,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, title, content, tag, created_at
            FROM items
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
