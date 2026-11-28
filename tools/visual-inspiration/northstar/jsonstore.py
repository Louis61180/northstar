from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import ImageCandidate, SessionState

STATE_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JsonStore:
    """One JSON file for dedupe, sessions, analysis cache and seen message ids."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._state = self._load()

    def _empty(self) -> dict[str, Any]:
        return {
            "version": STATE_VERSION,
            "meta": {},
            "images": {},
            "sessions": {},
            "seen_messages": {},
            "analysis": {},
        }

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return self._empty()
        state = self._empty()
        if isinstance(data, dict):
            for key in state:
                if key in data:
                    state[key] = data[key]
        return state

    def _save(self) -> None:
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temp, self.path)

    def get_meta(self, key: str, default: str = "") -> str:
        return str(self._state["meta"].get(key, default))

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._state["meta"][key] = value
            self._save()

    def seen_keys(self, days: int) -> set[str]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        return {
            key
            for key, entry in self._state["images"].items()
            if str(entry.get("last_seen", "")) >= cutoff
        }

    def recent_phashes(self, days: int) -> list[str]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        return [
            entry["phash"]
            for entry in self._state["images"].values()
            if entry.get("phash") and str(entry.get("last_seen", "")) >= cutoff
        ]

    def remember_image(self, candidate: ImageCandidate, phash: str, now: str | None = None) -> None:
        now = now or utc_now()
        with self._lock:
            entry = self._state["images"].get(candidate.key, {})
            entry.update(
                {
                    "payload": candidate.to_dict(),
                    "theme": candidate.theme,
                    "phash": phash or entry.get("phash", ""),
                    "first_seen": entry.get("first_seen", now),
                    "last_seen": now,
                }
            )
            self._state["images"][candidate.key] = entry
            self._save()

    def touch_seen(self, candidate: ImageCandidate, now: str | None = None) -> None:
        now = now or utc_now()
        with self._lock:
            entry = self._state["images"].setdefault(candidate.key, {"payload": candidate.to_dict()})
            entry["last_seen"] = now
            self._save()

    def get_analysis(self, source: str, source_id: str) -> tuple[dict[str, Any], str] | None:
        entry = self._state["analysis"].get(f"{source}:{source_id}")
        if not entry:
            return None
        return entry.get("payload", {}), entry.get("source_name", "heuristic")

    def save_analysis(
        self, source: str, source_id: str, analysis: dict[str, Any], source_name: str
    ) -> None:
        with self._lock:
            self._state["analysis"][f"{source}:{source_id}"] = {
                "payload": analysis,
                "source_name": source_name,
                "updated_at": utc_now(),
            }
            self._save()

    def save_session(self, session: SessionState) -> None:
        session.updated_at = utc_now()
        with self._lock:
            self._state["sessions"][session.id] = session.to_dict()
            self._save()

    def latest_session(self, openid: str) -> SessionState | None:
        sessions = [
            data for data in self._state["sessions"].values() if data.get("openid") == openid
        ]
        if not sessions:
            return None
        sessions.sort(key=lambda data: data.get("updated_at", ""), reverse=True)
        return SessionState.from_dict(sessions[0])

    def get_session(self, session_id: str) -> SessionState | None:
        data = self._state["sessions"].get(session_id)
        return SessionState.from_dict(data) if data else None

    def mark_message_once(self, message_id: str, openid: str = "") -> bool:
        if not message_id:
            return True
        with self._lock:
            if message_id in self._state["seen_messages"]:
                return False
            self._state["seen_messages"][message_id] = {
                "openid": openid,
                "received_at": utc_now(),
            }
            # Keep the file bounded; QQ message ids are only needed briefly.
            if len(self._state["seen_messages"]) > 2000:
                for key in list(self._state["seen_messages"])[:500]:
                    self._state["seen_messages"].pop(key, None)
            self._save()
            return True

    def stats(self) -> dict[str, Any]:
        return {
            "images": len(self._state["images"]),
            "sessions": len(self._state["sessions"]),
            "favorites": self._favorites_count(),
        }

    def _favorites_count(self) -> int:
        path = self.path.parent / "favorites.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return len(data.get("items", []))
        except (OSError, json.JSONDecodeError):
            return 0
