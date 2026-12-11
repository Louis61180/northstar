from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_SUMMARY_LENGTH = 80
MAX_TAGS = 4
MAX_TAG_LENGTH = 20

SYSTEM_PROMPT = (
    "你是 Northstar 个人知识整理助手。请根据用户录入的内容，"
    "提炼 1 句简洁的中文核心摘要（不超过 60 字），以及 1 到 4 个简短的中文或英文主题标签。"
    '必须严格返回 JSON 对象，格式为：{"summary": "...", "tags": ["标签1", "标签2"]}。'
    "不要输出任何额外说明或 Markdown 标记。"
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class EnrichmentResult:
    summary: str | None
    tags: list[str]
    degraded: bool = False


def normalize_summary(
    summary: str | None,
    *,
    max_length: int = MAX_SUMMARY_LENGTH,
) -> str | None:
    if not isinstance(summary, str):
        return None
    cleaned = re.sub(r"\s+", " ", summary).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        return cleaned[: max_length - 1].rstrip() + "…"
    return cleaned


def normalize_tags(
    raw_tags: Iterable[Any] | None,
    *,
    max_tags: int = MAX_TAGS,
    max_tag_length: int = MAX_TAG_LENGTH,
) -> list[str]:
    if raw_tags is None:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw_tags:
        if not isinstance(item, str):
            continue
        cleaned = re.sub(r"\s+", " ", item).strip().lstrip("#").strip()
        if not cleaned:
            continue
        if len(cleaned) > max_tag_length:
            cleaned = cleaned[:max_tag_length].rstrip()
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) >= max_tags:
            break
    return result


def parse_enrichment_json(raw_text: str) -> tuple[str | None, list[str]] | None:
    if not isinstance(raw_text, str):
        return None
    text = raw_text.strip()
    if not text:
        return None

    fenced = _FENCE_RE.match(text)
    if fenced:
        text = fenced.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict):
        return None

    raw_summary = data.get("summary")
    summary = normalize_summary(raw_summary) if isinstance(raw_summary, str) else None

    raw_tags = data.get("tags")
    tags = normalize_tags(raw_tags) if isinstance(raw_tags, list) else []

    if summary is None and not tags:
        return None

    return summary, tags


def _get_timeout_seconds() -> float:
    raw = os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _call_deepseek_api(
    *,
    content: str,
    title: str | None = None,
) -> tuple[str | None, list[str]] | None:
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        return None

    base_url = (
        os.getenv("DEEPSEEK_BASE_URL", DEFAULT_DEEPSEEK_BASE_URL).strip()
        or DEFAULT_DEEPSEEK_BASE_URL
    ).rstrip("/")
    model = (
        os.getenv("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL).strip()
        or DEFAULT_DEEPSEEK_MODEL
    )
    timeout = _get_timeout_seconds()

    user_prompt = f"标题：{title}\n内容：{content}" if title else f"内容：{content}"

    payload = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
    except Exception as exc:
        logger.warning("DeepSeek enrichment failed, degrading gracefully: %s", exc)
        return None

    try:
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            return None
        message = choices[0].get("message")
        if not isinstance(message, dict):
            return None
        raw_content = message.get("content")
        if not isinstance(raw_content, str):
            return None
    except Exception as exc:
        logger.warning("Unexpected DeepSeek response shape: %s", exc)
        return None

    parsed = parse_enrichment_json(raw_content)
    if parsed is None:
        logger.warning("DeepSeek returned non-JSON or empty enrichment payload")
    return parsed


def enrich_item_content(
    *,
    content: str,
    title: str | None = None,
    manual_summary: str | None = None,
    manual_tags: Iterable[str] | None = None,
) -> EnrichmentResult:
    cleaned_manual_summary = normalize_summary(manual_summary)
    cleaned_manual_tags = normalize_tags(manual_tags)

    if cleaned_manual_summary is not None and len(cleaned_manual_tags) > 0:
        return EnrichmentResult(
            summary=cleaned_manual_summary,
            tags=cleaned_manual_tags,
            degraded=False,
        )

    ai_result = _call_deepseek_api(content=content, title=title)
    if ai_result is None:
        return EnrichmentResult(
            summary=cleaned_manual_summary,
            tags=cleaned_manual_tags,
            degraded=True,
        )

    ai_summary, ai_tags = ai_result
    final_summary = (
        cleaned_manual_summary if cleaned_manual_summary is not None else ai_summary
    )
    final_tags = normalize_tags([*cleaned_manual_tags, *ai_tags])
    return EnrichmentResult(
        summary=final_summary,
        tags=final_tags,
        degraded=False,
    )
