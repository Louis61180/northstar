from contextlib import asynccontextmanager
import hmac
import os
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from backend.app.db import create_item, init_db, list_items
from backend.app.services.ai_enricher import enrich_item_content, normalize_tags


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="Northstar API", version="0.1.0", lifespan=lifespan)

LOCAL_DEV_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

LAN_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|"
    r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3})(:\d+)?$"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_DEV_ORIGINS,
    allow_origin_regex=LAN_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class ItemCreate(BaseModel):
    title: str | None = None
    content: str
    tag: str | None = None
    summary: str | None = None
    tags: list[str] | None = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content must not be empty or whitespace")
        return cleaned

    @field_validator("title", "tag", "summary")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("tags")
    @classmethod
    def normalize_optional_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_tags(value)


class ItemRead(BaseModel):
    id: int
    title: str | None = None
    content: str
    tag: str | None = None
    summary: str | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: str


def require_api_token(authorization: str | None = Header(default=None)) -> None:
    expected_token = os.getenv("NORTHSTAR_API_TOKEN", "").strip()
    if not expected_token:
        return

    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, provided_token = authorization.strip().partition(" ")
    if scheme.lower() != "bearer" or not provided_token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not hmac.compare_digest(provided_token.strip(), expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API token",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "northstar-api",
        "version": "0.1.0",
    }


@app.post(
    "/api/items",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_token)],
)
def post_item(payload: ItemCreate) -> dict[str, object]:
    manual_tags: list[str] = []
    if payload.tag:
        manual_tags.append(payload.tag)
    if payload.tags:
        manual_tags.extend(payload.tags)

    enriched = enrich_item_content(
        content=payload.content,
        title=payload.title,
        manual_summary=payload.summary,
        manual_tags=manual_tags,
    )
    resolved_tag = (
        payload.tag
        if payload.tag is not None
        else (enriched.tags[0] if enriched.tags else None)
    )
    return create_item(
        title=payload.title,
        content=payload.content,
        tag=resolved_tag,
        summary=enriched.summary,
        tags=enriched.tags,
    )


@app.get("/api/items", response_model=list[ItemRead])
def get_items(
    limit: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
) -> list[dict[str, object]]:
    return list_items(limit=limit, q=q, tag=tag)
