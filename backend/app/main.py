from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, field_validator

from backend.app.db import create_item, init_db, list_items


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

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content must not be empty or whitespace")
        return cleaned

    @field_validator("title", "tag")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ItemRead(BaseModel):
    id: int
    title: str | None = None
    content: str
    tag: str | None = None
    created_at: str


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "northstar-api",
        "version": "0.1.0",
    }


@app.post("/api/items", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def post_item(payload: ItemCreate) -> dict[str, object]:
    return create_item(
        title=payload.title,
        content=payload.content,
        tag=payload.tag,
    )


@app.get("/api/items", response_model=list[ItemRead])
def get_items(
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict[str, object]]:
    return list_items(limit=limit)
