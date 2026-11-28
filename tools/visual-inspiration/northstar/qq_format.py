from __future__ import annotations

from typing import Iterable

from .followup import SOURCE_NAMES
from .models import ImageCard, SessionState

CURATOR = (
    "── NORTHSTAR CURATOR ──\n"
    "今日 5 张里，哪一张的留白或配色最吸引你？\n"
    "· 回复 [1~5]：深度拆解构图网格、光影与配色\n"
    "· 回复 [借鉴 1~5]：迁移到 Northstar 首页或卡片\n"
    "· 回复 [收藏 1~5]：存入本地灵感库（不改正式视觉规范）"
)


def format_intro(session: SessionState, first_batch: int) -> str:
    from .themes import theme_names

    themes = theme_names(session.themes) if session.themes else "主题轮换"
    total = len(session.cards)
    if total == 0:
        return (
            "NORTHSTAR · 今日视觉灵感\n"
            "今天四个来源都没有返回可用图片。请稍后再试；我不会用占位图或编造来源。"
        )
    lines = [
        "NORTHSTAR · 今日视觉灵感",
        "Find Your Direction.",
        f"主题：{themes}",
        f"共 {total} 张。先发前 {min(first_batch, total)} 张原生图片，",
    ]
    if first_batch < total or not session.analysis_sent:
        lines.append("看完回复「继续」，收剩下的图和全部分析。")
    else:
        lines.append("分析会在下一条发来。")
    return "\n".join(lines)


def _short(text: str, limit: int = 70) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _palette_hex(card: ImageCard, limit: int = 4) -> str:
    return " ".join(entry["hex"] for entry in (card.palette or [])[:limit])


def _card_block(card: ImageCard, index: int, total: int) -> str:
    c = card.candidate
    source = SOURCE_NAMES.get(c.source, c.source)
    author = c.author if c.author and c.author != "Unknown" else "未标注"
    institution = f" / {c.institution}" if c.institution else ""
    slot = card.slot_label or "视觉灵感"
    lines = [
        f"NORTHSTAR VISUAL · [{index:02d}/{total:02d}] {slot}",
        f"《{_short(c.title)}》 — {author}{institution}",
        "",
        f"▸ 视觉焦点：{card.analysis.get('focus', '未记录')}",
        f"▸ 构图与光影：{card.analysis.get('composition', '')} {card.analysis.get('light', '')}".strip(),
        f"▸ 色彩逻辑：{card.analysis.get('color', '')} 色板：{_palette_hex(card)}",
        f"▸ Origin：{c.page_url or '未提供'}",
        f"▸ 许可：{c.license_name or '未标注'}",
    ]
    return "\n".join(lines)


def format_analysis_chunks(cards: list[ImageCard], max_chars: int = 1500) -> list[str]:
    """Split the five card texts into at most two QQ text messages."""
    if not cards:
        return ["这组图没有可用的分析记录。"]
    total = len(cards)
    blocks = [_card_block(card, index, total) for index, card in enumerate(cards, start=1)]
    chunks: list[str] = []
    current = ""
    for block in blocks:
        candidate = (current + "\n\n" + block).strip() if current else block
        if len(candidate) > max_chars and current:
            chunks.append(current.rstrip())
            current = block
        else:
            current = candidate
    if current.strip():
        chunks.append(current.rstrip())
    if chunks:
        chunks[-1] = chunks[-1] + "\n\n" + CURATOR
    return chunks


def format_markdown(cards: list[ImageCard]) -> str:
    """One Markdown message with five public image URLs (optional mode)."""
    lines = ["**NORTHSTAR · 今日视觉灵感**", "Find Your Direction.", ""]
    for index, card in enumerate(cards, start=1):
        c = card.candidate
        source = SOURCE_NAMES.get(c.source, c.source)
        lines.append(f"**{index:02d}《{c.title}》**")
        lines.append(f"![{c.title}]({c.image_url})")
        lines.append(f"{source} ｜ {c.author} ｜ {c.license_name or '许可未标注'}")
        for key, label in (
            ("composition", "构图"),
            ("color", "色彩"),
            ("light", "光影"),
            ("negative_space", "留白"),
            ("design_language", "设计语言"),
        ):
            value = card.analysis.get(key)
            if value:
                lines.append(f"{label}：{value}")
        if c.page_url:
            lines.append(f"[原网页]({c.page_url})")
        lines.append("")
    return "\n".join(lines).strip()


def format_help() -> str:
    return (
        "NORTHSTAR · Find Your Direction.\n"
        "发「开启今日视觉灵感」，我会从 Met、NASA、Unsplash 里选 5 张不同领域的图，"
        "附上来源、许可和简短审美分析。\n"
        "图片会按 QQ 原生图片消息分批发送；看完一批回复「继续」。\n"
        "也可以直接问：第二张为什么好看 / 第三张的构图 / 这组配色 / 哪张适合首页。"
    )


def format_error(reason: str = "") -> str:
    text = "这次取图没有完成。图片来源可能暂时不可用，我不会用占位图或编造信息。"
    if reason:
        text += f"\n原因：{reason[:200]}"
    text += "\n稍后再发「开启今日视觉灵感」试一次。"
    return text


def format_continue_empty() -> str:
    return "这一组已经发完了。发「开启今日视觉灵感」可以生成新的一组。"
