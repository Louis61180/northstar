from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .config import load_settings
from .followup import answer_followup
from .pipeline import VisualInspirationService


class GenerateRequest(BaseModel):
    openid: str = Field(default="local-api", max_length=128)
    count: int = Field(default=5, ge=1, le=8)


class FollowupRequest(BaseModel):
    openid: str = Field(default="local-api", max_length=128)
    text: str = Field(min_length=1, max_length=500)


def create_app() -> FastAPI:
    settings = load_settings()
    service = VisualInspirationService(settings)
    app = FastAPI(title="Northstar Visual Inspiration", version="0.1.0")
    app.state.service = service

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "qq_configured": settings.qq_configured,
            "db": service.store.stats(),
        }

    @app.post("/api/visual/generate")
    async def generate(request: GenerateRequest) -> dict[str, Any]:
        session = await service.generate(request.openid, count=request.count)
        return {
            "session_id": session.id,
            "themes": session.themes,
            "cards": [card.to_dict() for card in session.cards],
        }

    @app.post("/api/visual/followup")
    async def followup(request: FollowupRequest) -> dict[str, Any]:
        session = service.latest_session(request.openid)
        if not session:
            return {"answer": "还没有生成今日视觉灵感。", "session_id": None}
        answer = answer_followup(
            session, request.text, settings.data_dir / "favorites.json"
        )
        service.store.save_session(session)
        return {"answer": answer, "session_id": session.id, "last_index": session.last_index}

    @app.get("/api/visual/session/{openid}")
    async def session(openid: str) -> dict[str, Any]:
        current = service.latest_session(openid)
        if not current:
            return {"session": None}
        return {"session": current.to_dict()}

    return app
