from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ImageCandidate:
    source: str
    source_id: str
    theme: str
    title: str = "Untitled"
    author: str = "Unknown"
    institution: str = ""
    page_url: str = ""
    image_url: str = ""
    thumb_url: str = ""
    license_name: str = ""
    license_url: str = ""
    description: str = ""
    date: str = ""
    medium: str = ""
    department: str = ""
    tags: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    public_domain: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_id}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImageCandidate":
        allowed = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class ImageCard:
    candidate: ImageCandidate
    local_path: str
    palette: list[dict[str, Any]]
    features: dict[str, Any]
    analysis: dict[str, str]
    analysis_source: str
    fetched_at: str
    slot_label: str = ""

    @property
    def title(self) -> str:
        return self.candidate.title

    @property
    def image_url(self) -> str:
        return self.candidate.image_url

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["candidate"] = self.candidate.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImageCard":
        data = dict(data)
        data["candidate"] = ImageCandidate.from_dict(data["candidate"])
        return cls(**data)


@dataclass
class SessionState:
    id: str
    openid: str
    created_at: str
    updated_at: str
    cards: list[ImageCard] = field(default_factory=list)
    pending_index: int = 0
    last_index: int = 0
    analysis_sent: bool = False
    themes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "openid": self.openid,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "cards": [c.to_dict() for c in self.cards],
            "pending_index": self.pending_index,
            "last_index": self.last_index,
            "analysis_sent": self.analysis_sent,
            "themes": self.themes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionState":
        data = dict(data)
        data["cards"] = [ImageCard.from_dict(c) for c in data.get("cards", [])]
        return cls(**data)
