"""Lightweight QQ Bot quick-capture adapter for Northstar.

Parses `#记 <内容>` commands (with optional first-line title or automatic
first-sentence title extraction), submits the note to Northstar's
`POST /api/items` endpoint with optional Bearer token authentication, and
returns a formatted receipt string containing summary and tags.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
import re
import sys
from typing import Any, Callable, Mapping
from urllib import error as urllib_error
from urllib import request as urllib_request

DEFAULT_API_URL = "http://127.0.0.1:8792/api/items"
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_EXPLICIT_TITLE_LEN = 40
MAX_AUTO_TITLE_LEN = 28

_COMMAND_RE = re.compile(r"^#记(?:[\s:：]+(.*)|\s*)$", re.DOTALL)
_TITLE_PREFIX_RE = re.compile(r"^(?:#\s*|标题\s*[:：]\s*)")
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;\r\n]+")

TransportFunc = Callable[[str, dict[str, Any], dict[str, str], float], tuple[int, str]]


class CaptureError(RuntimeError):
    """Raised when submitting a captured item to Northstar fails."""


@dataclass(frozen=True)
class ParsedCapture:
    title: str
    content: str


def _extract_auto_title(content: str, max_len: int = MAX_AUTO_TITLE_LEN) -> str:
    first_sentence = ""
    for segment in _SENTENCE_SPLIT_RE.split(content):
        cleaned = " ".join(segment.split())
        if cleaned:
            first_sentence = cleaned
            break

    candidate = first_sentence or " ".join(content.split())
    if len(candidate) <= max_len:
        return candidate
    return f"{candidate[: max_len - 1].rstrip()}…"


def parse_capture_command(raw_message: str) -> ParsedCapture | None:
    """Parse a `#记` command into `(title, content)`.

    Returns `None` if the message is not a `#记` command.
    Raises `ValueError` if `#记` is present without body content.
    """
    stripped = raw_message.strip()
    match = _COMMAND_RE.match(stripped)
    if not match:
        return None

    body = (match.group(1) or "").strip()
    if not body:
        raise ValueError("内容为空，请在 #记 后输入要记录的内容。")

    lines = [line.strip() for line in body.splitlines()]
    non_empty_indices = [idx for idx, line in enumerate(lines) if line]
    if len(non_empty_indices) >= 2:
        first_idx = non_empty_indices[0]
        first_line = _TITLE_PREFIX_RE.sub("", lines[first_idx]).strip()
        rest_body = "\n".join(lines[first_idx + 1 :]).strip()
        if first_line and len(first_line) <= MAX_EXPLICIT_TITLE_LEN and rest_body:
            return ParsedCapture(title=first_line, content=rest_body)

    return ParsedCapture(title=_extract_auto_title(body), content=body)


def _urllib_transport(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
) -> tuple[int, str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib_request.Request(url=url, data=data, headers=headers, method="POST")
    try:
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            body_text = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), body_text
    except urllib_error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        return int(exc.code), body_text
    except urllib_error.URLError as exc:
        raise CaptureError(f"无法连接 Northstar 服务：{exc.reason}") from exc
    except TimeoutError as exc:
        raise CaptureError("请求 Northstar 服务超时。") from exc


def submit_capture(
    parsed: ParsedCapture,
    *,
    api_url: str | None = None,
    api_token: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    transport: TransportFunc | None = None,
) -> dict[str, Any]:
    """POST parsed note to Northstar `/api/items` and return the created item."""
    target_url = (api_url or os.getenv("NORTHSTAR_API_URL") or DEFAULT_API_URL).strip()
    token = (
        api_token
        if api_token is not None
        else os.getenv("NORTHSTAR_API_TOKEN", "")
    ).strip()

    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload: dict[str, Any] = {
        "title": parsed.title,
        "content": parsed.content,
    }
    sender = transport or _urllib_transport
    status_code, response_text = sender(target_url, payload, headers, timeout)

    if status_code == 401:
        raise CaptureError("Northstar 鉴权失败（401），请检查 NORTHSTAR_API_TOKEN。")
    if status_code not in (200, 201):
        detail = response_text.strip() or f"HTTP {status_code}"
        raise CaptureError(f"Northstar 写入失败（{status_code}）：{detail}")

    try:
        data = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise CaptureError("Northstar 返回了非 JSON 响应。") from exc

    if not isinstance(data, dict):
        raise CaptureError("Northstar 返回的响应格式异常。")
    return data


def format_receipt(item: Mapping[str, Any]) -> str:
    """Format a created Northstar item into a concise QQ Bot reply."""
    item_id = item.get("id")
    title = str(item.get("title") or "未命名条目").strip()
    summary = str(item.get("summary") or "").strip() or "（暂无摘要）"

    raw_tags = item.get("tags")
    tags: list[str] = []
    if isinstance(raw_tags, list):
        tags = [str(tag).strip() for tag in raw_tags if str(tag).strip()]
    if not tags and item.get("tag"):
        fallback_tag = str(item["tag"]).strip()
        if fallback_tag:
            tags = [fallback_tag]

    tags_text = " ".join(f"#{tag}" for tag in tags) if tags else "#未分类"
    id_suffix = f"（#{item_id}）" if item_id is not None else ""

    return (
        f"✅ 已入库 Northstar{id_suffix}\n"
        f"标题：{title}\n"
        f"摘要：{summary}\n"
        f"标签：{tags_text}"
    )


def handle_qq_message(
    raw_message: str,
    *,
    api_url: str | None = None,
    api_token: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    transport: TransportFunc | None = None,
) -> str | None:
    """Top-level QQ Bot handler.

    Returns `None` for non-command messages, or a user-facing reply string.
    """
    try:
        parsed = parse_capture_command(raw_message)
    except ValueError:
        return "用法：#记 <内容>（支持首行写标题、换行写正文）"

    if parsed is None:
        return None

    try:
        created = submit_capture(
            parsed,
            api_url=api_url,
            api_token=api_token,
            timeout=timeout,
            transport=transport,
        )
    except CaptureError as exc:
        return f"❌ {exc}"

    return format_receipt(created)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Northstar QQ Bot 快捷录入 CLI（解析 #记 指令并写入 /api/items）"
    )
    parser.add_argument(
        "message",
        nargs="?",
        help="QQ 消息原文（例如 '#记 标题\\n正文'）；省略时从标准输入读取",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help=f"覆盖 NORTHSTAR_API_URL（默认 {DEFAULT_API_URL}）",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="覆盖 NORTHSTAR_API_TOKEN",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"请求超时秒数（默认 {DEFAULT_TIMEOUT_SECONDS}）",
    )
    args = parser.parse_args(argv)

    raw_message = args.message if args.message is not None else sys.stdin.read()
    reply = handle_qq_message(
        raw_message,
        api_url=args.api_url,
        api_token=args.token,
        timeout=args.timeout,
    )
    if reply is None:
        return 0

    print(reply)
    return 1 if reply.startswith("❌") else 0


if __name__ == "__main__":
    raise SystemExit(main())
