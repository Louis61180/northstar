from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .favorites import add_favorite
from .models import ImageCard, SessionState

SOURCE_NAMES = {
    "met": "The Met",
    "nasa": "NASA",
    "unsplash": "Unsplash",
    "trove": "Trove",
}

CHINESE_NUMBERS = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
}

INTENTS = {
    "composition": ("构图", "布局", "三分", "对称", "视觉引导", "视线"),
    "color": ("配色", "色彩", "颜色", "色调", "冷暖", "饱和"),
    "light": ("光影", "光线", "明暗", "对比", "曝光", "暗部", "高光"),
    "focus": ("焦点", "主体", "视觉中心", "重点"),
    "negative_space": ("留白", "呼吸", "空白"),
    "space": ("空间", "纵深", "层次", "比例", "画幅", "横", "竖"),
    "suitability": ("首页", "封面", "适合", "能用", "可用", "适配"),
    "source": ("来源", "链接", "作者", "许可", "版权", "哪里", "出处"),
    "design_language": ("设计语言", "风格", "气质", "借鉴", "编辑感"),
}

WHY = ("为什么好看", "为什么好", "好看在哪", "好在哪里", "为什么", "妙")
SUMMARY = ("总结", "共同", "这组", "整体", "一起", "规律", "共性")
LIST = ("都有哪些", "列表", "哪几张", "全部", "清单")


def _parse_command(text: str) -> tuple[str, int] | None:
    stripped = text.strip()
    match = re.fullmatch(r"[\[\(【]?\s*([1-5])\s*[\]\)】]?", stripped)
    if match:
        return "deep", int(match.group(1))
    match = re.search(r"(借鉴|收藏)\s*[\[\(【]?\s*([1-5])", stripped)
    if match:
        return ("borrow" if match.group(1) == "借鉴" else "favorite"), int(match.group(2))
    return None


def _deep_dive(card: ImageCard, index: int) -> str:
    c = card.candidate
    palette = " ".join(f"{e.get('hex')}" for e in (card.palette or [])[:5])
    labels = (
        ("focus", "视觉焦点"),
        ("composition", "构图"),
        ("light", "光影"),
        ("negative_space", "留白"),
        ("space", "空间关系"),
        ("color", "色彩逻辑"),
        ("design_language", "设计语言"),
        ("suitability", "Northstar 适配"),
    )
    lines = [
        f"第 {index} 张《{_short(c.title)}》",
        f"{c.author} / {c.institution} ｜ {SOURCE_NAMES.get(c.source, c.source)} ｜ {c.license_name or '许可未标注'}",
        "",
    ]
    for key, label in labels:
        lines.append(f"▸ {label}：{card.analysis.get(key, '未记录')}")
    if palette:
        lines.append(f"▸ 色板：{palette}")
    if c.page_url:
        lines.append(f"▸ Origin：{c.page_url}")
    return "\n".join(lines)


def _borrow(card: ImageCard, index: int) -> str:
    palette = card.palette or []
    hexes = " / ".join(e.get("hex", "") for e in palette[:3]) or "从原图中提取"
    negative = card.features.get("negative_space", 0)
    focal = card.features.get("focal_position", "中心")
    contrast = card.features.get("contrast", 0)
    saturation = card.features.get("saturation", 0)
    lines = [
        f"把第 {index} 张迁移到 Northstar（建议，不改正式视觉规范）：",
        f"色彩：以 {hexes} 作为配色候选；正文优先米白/浅灰，标题用炭黑，避免再叠加高饱和色。",
        f"留白：低细节区域约 {negative:.0%}；首页或卡片可保留相近比例的空白给标题，不要用装饰填满。",
        f"构图：焦点在{focal}；卡片可把标题放在相对一侧，形成明确的阅读入口。",
        f"明暗：对比度 {contrast:.2f}、饱和度 {saturation:.2f}；若用于长文阅读，建议把对比再压低一档。",
        "注意：这只是迁移建议；正式视觉规范仍以 Northstar-视觉规则.md 为准。",
    ]
    return "\n".join(lines)


def _parse_index(text: str) -> int | None:
    match = re.search(r"第\s*([1-8一二两三四五六七八])\s*[张幅个]?", text)
    if not match:
        return None
    token = match.group(1)
    if token.isdigit():
        return int(token)
    return CHINESE_NUMBERS.get(token)


def _detect_intents(text: str) -> list[str]:
    found = []
    for key, words in INTENTS.items():
        if any(word in text for word in words):
            found.append(key)
    return found


def _short(text: str, limit: int = 70) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _card_header(card: ImageCard, index: int) -> str:
    c = card.candidate
    source = SOURCE_NAMES.get(c.source, c.source)
    author = f" · {c.author}" if c.author and c.author != "Unknown" else ""
    return f"第 {index} 张《{_short(c.title)}》（{source}{author}）"


def _card_source(card: ImageCard) -> str:
    c = card.candidate
    lines = []
    if c.page_url:
        lines.append(f"原网页：{c.page_url}")
    if c.license_name:
        lines.append(f"许可：{c.license_name}")
    return "\n".join(lines)


def _field(card: ImageCard, key: str) -> str:
    return card.analysis.get(key, "这张图暂未记录这一项。")


def _specific_answer(card: ImageCard, index: int, intents: list[str]) -> str:
    if not intents:
        parts = [_card_header(card, index)]
        labels = (
            ("composition", "构图"),
            ("color", "色彩"),
            ("light", "光影"),
            ("negative_space", "留白"),
            ("design_language", "设计语言"),
        )
        for key, label in labels:
            parts.append(f"{label}：{_field(card, key)}")
        source = _card_source(card)
        if source:
            parts.append(source)
        return "\n".join(parts)

    if "source" in intents and len(intents) == 1:
        c = card.candidate
        return "\n".join(
            [
                _card_header(card, index),
                f"作者：{c.author}",
                f"机构：{c.institution}",
                f"日期：{c.date or '未标注'}",
                f"媒介：{c.medium or '未标注'}",
                _card_source(card),
            ]
        )

    if "why" in intents or intents == ["why"]:
        keys = ["composition", "color", "light", "design_language"]
    else:
        keys = [key for key in intents if key in card.analysis]

    if not keys:
        return _specific_answer(card, index, [])

    labels = {
        "composition": "构图",
        "color": "色彩",
        "light": "光影",
        "focus": "焦点",
        "negative_space": "留白",
        "space": "空间",
        "design_language": "设计语言",
        "suitability": "Northstar 适配",
    }
    parts = [_card_header(card, index)]
    for key in keys:
        parts.append(f"{labels.get(key, key)}：{_field(card, key)}")
    return "\n".join(parts)


def _aggregate(cards: list[ImageCard]) -> str:
    if not cards:
        return "这组图还没有记录。"
    color_counter: Counter[str] = Counter()
    orientations: Counter[str] = Counter()
    saturations = []
    contrasts = []
    negatives = []
    for card in cards:
        palette = card.palette or []
        if palette:
            color_counter[palette[0]["name"]] += 1
        f = card.features
        saturations.append(float(f.get("saturation", 0)))
        contrasts.append(float(f.get("contrast", 0)))
        negatives.append(float(f.get("negative_space", 0)))
        orientations[str(f.get("orientation", "方形"))] += 1

    top_colors = "、".join(name for name, _ in color_counter.most_common(3)) or "中性色"
    orientation_text = "、".join(f"{name}{count} 张" for name, count in orientations.most_common())
    avg_sat = sum(saturations) / len(saturations)
    avg_con = sum(contrasts) / len(contrasts)
    avg_neg = sum(negatives) / len(negatives)

    if avg_sat < 0.3:
        sat_text = "整体偏低饱和"
    elif avg_sat < 0.45:
        sat_text = "整体中等饱和"
    else:
        sat_text = "整体饱和度偏高"
    if avg_con > 0.22:
        con_text = "明暗反差明显"
    elif avg_con < 0.12:
        con_text = "反差被压低、光线平缓"
    else:
        con_text = "明暗关系温和"
    if avg_neg > 0.4:
        neg_text = "留白充足"
    elif avg_neg > 0.25:
        neg_text = "留白适中"
    else:
        neg_text = "信息密度偏高、留白较少"

    return (
        f"这组 {len(cards)} 张的共同点（基于像素统计，不是主观断言）：\n"
        f"主色集中在{top_colors}；{sat_text}（平均饱和度 {avg_sat:.2f}），"
        f"{con_text}（平均对比度 {avg_con:.2f}），{neg_text}（平均低细节区域 {avg_neg:.0%}）。\n"
        f"画幅：{orientation_text}。\n"
        "共同设计语言：整体更接近编辑型知识媒体的视觉——克制、留白优先、"
        "让图片承担气氛与材料感，而不是堆叠信息。若用于 Northstar，"
        "建议把标题放在低细节区域，并优先选择横向、低饱和的图做首页；"
        "竖向或高密度图留给内页。"
    )


def _list_sources(cards: list[ImageCard]) -> str:
    lines = ["这组图的来源："]
    for index, card in enumerate(cards, start=1):
        c = card.candidate
        lines.append(f"{index}. 《{c.title}》· {SOURCE_NAMES.get(c.source, c.source)}")
        if c.page_url:
            lines.append(f"   {c.page_url}")
        if c.license_name:
            lines.append(f"   许可：{c.license_name}")
    return "\n".join(lines)


def answer_followup(
    session: SessionState, text: str, favorites_path: Path | None = None
) -> str:
    text = (text or "").strip()
    cards = session.cards
    if not cards:
        return "还没有生成今日视觉灵感。先发「开启今日视觉灵感」。"

    command = _parse_command(text)
    if command:
        action, index = command
        if not (1 <= index <= len(cards)):
            return f"这组只有 {len(cards)} 张，回复 [1~{len(cards)}] 之间的编号。"
        card = cards[index - 1]
        session.last_index = index
        if action == "deep":
            return _deep_dive(card, index)
        if action == "borrow":
            return _borrow(card, index)
        if action == "favorite":
            if favorites_path is None:
                return "灵感库路径未配置，暂时不能收藏。"
            entry, created = add_favorite(favorites_path, card)
            if created:
                return (
                    f"已存入本地灵感库：第 {index} 张《{card.candidate.title}》\n"
                    f"来源：{SOURCE_NAMES.get(card.candidate.source, card.candidate.source)} ｜ "
                    f"{entry['saved_at']}\n"
                    "仅入灵感库，不修改 Northstar-视觉规则.md。"
                )
            return f"这张已经在灵感库里了：第 {index} 张《{card.candidate.title}》。"

    if any(word in text for word in LIST):
        return _list_sources(cards)
    if any(word in text for word in SUMMARY):
        return _aggregate(cards)

    index = _parse_index(text)
    intents = _detect_intents(text)
    if any(word in text for word in WHY):
        intents.append("why")
        intents = list(dict.fromkeys(intents))

    if index and 1 <= index <= len(cards):
        session.last_index = index
        return _specific_answer(cards[index - 1], index, intents)

    if intents and intents != ["why"]:
        target = session.last_index or 0
        if target and 1 <= target <= len(cards):
            return _specific_answer(cards[target - 1], target, intents)
        # No target: answer across the set without pretending it is one image.
        if "source" in intents:
            return _list_sources(cards)
        return _aggregate(cards)

    if session.last_index and 1 <= session.last_index <= len(cards):
        return _specific_answer(cards[session.last_index - 1], session.last_index, [])

    return (
        "我可以基于这组图已经记录的分析继续回答。可以这样问：\n"
        "· 第二张为什么好看？\n"
        "· 分析第三张的构图\n"
        "· 这组图的配色有什么共同点？\n"
        "· 哪张适合做 Northstar 首页？\n"
        "· 把来源和许可列出来"
    )
