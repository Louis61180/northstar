from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import ImageCard

CHINA_TZ = timezone(timedelta(hours=8))


def _load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"version": 1, "items": []}


def add_favorite(path: Path, card: ImageCard, reason: str = "") -> tuple[dict[str, Any], bool]:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _load(path)
    key = card.candidate.key
    for item in data["items"]:
        if item.get("id") == key:
            return item, False

    palette = card.palette or []
    visual_keywords = [entry.get("name", "") for entry in palette[:3]]
    design_language = card.analysis.get("design_language", "")
    if design_language:
        visual_keywords.append(design_language[:40])

    entry = {
        "id": key,
        "title": card.candidate.title,
        "author": card.candidate.author,
        "institution": card.candidate.institution,
        "source": card.candidate.source,
        "page_url": card.candidate.page_url,
        "image_url": card.candidate.image_url,
        "license": card.candidate.license_name,
        "saved_at": datetime.now(CHINA_TZ).isoformat(timespec="seconds"),
        "reason": reason or "用户收藏",
        "visual_keywords": visual_keywords,
        "palette": [{"hex": e.get("hex"), "name": e.get("name"), "share": e.get("share")} for e in palette],
        "design_elements": {
            "composition": card.analysis.get("composition", ""),
            "light": card.analysis.get("light", ""),
            "negative_space": card.analysis.get("negative_space", ""),
            "space": card.analysis.get("space", ""),
        },
        "suitable_for_northstar": card.analysis.get("suitability", ""),
        "slot": card.slot_label,
    }
    data["items"].append(entry)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
    return entry, True
