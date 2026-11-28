from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    data_dir: Path
    db_path: Path
    image_dir: Path

    qq_appid: str
    qq_secret: str
    qq_sandbox: bool
    qq_send_mode: str
    qq_owner_openid: str

    unsplash_access_key: str

    vision_provider: str
    ollama_base_url: str
    ollama_model: str
    vision_base_url: str
    vision_api_key: str
    vision_model: str

    card_count: int
    seen_days: int
    http_timeout: float
    max_image_bytes: int

    @property
    def qq_configured(self) -> bool:
        return bool(self.qq_appid and self.qq_secret)


def load_settings() -> Settings:
    data_dir = Path(os.getenv("NORTHSTAR_DATA_DIR") or (BASE_DIR / "data")).expanduser()
    data_dir.mkdir(parents=True, exist_ok=True)
    image_dir = data_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        base_dir=BASE_DIR,
        data_dir=data_dir,
        db_path=data_dir / "northstar.sqlite3",
        image_dir=image_dir,
        qq_appid=os.getenv("QQ_APPID", "").strip(),
        qq_secret=os.getenv("QQ_APPSECRET", "").strip(),
        qq_sandbox=_bool("QQ_SANDBOX", True),
        qq_send_mode=os.getenv("QQ_SEND_MODE", "media").strip().lower(),
        qq_owner_openid=os.getenv("QQ_OWNER_OPENID", "").strip(),
        unsplash_access_key=os.getenv("UNSPLASH_ACCESS_KEY", "").strip(),
        vision_provider=os.getenv("VISION_PROVIDER", "auto").strip().lower(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:3b").strip(),
        vision_base_url=os.getenv("VISION_BASE_URL", "").strip().rstrip("/"),
        vision_api_key=os.getenv("VISION_API_KEY", "").strip(),
        vision_model=os.getenv("VISION_MODEL", "").strip(),
        card_count=max(1, min(8, _int("CARD_COUNT", 5))),
        seen_days=max(1, _int("SEEN_DAYS", 30)),
        http_timeout=max(5.0, _float("HTTP_TIMEOUT", 30.0)),
        max_image_bytes=max(1_000_000, _int("MAX_IMAGE_BYTES", 15_000_000)),
    )
