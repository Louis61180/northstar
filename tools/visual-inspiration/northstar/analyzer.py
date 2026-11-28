from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx

from .config import Settings
from .models import ImageCard

log = logging.getLogger(__name__)

ANALYSIS_KEYS = (
    "composition",
    "color",
    "light",
    "focus",
    "negative_space",
    "space",
    "design_language",
    "suitability",
)

VLM_PROMPT = """你是 Northstar 的视觉编辑，风格是「现代知识媒体 × 金融研究机构 × 科技产品」：简洁、克制、有质感。
请只看这张图片本身，输出 JSON，不要输出 Markdown 代码块，不要编造图片里没有的东西。
键与要求：
- composition：构图（1-2 句，主体位置、三分法/对称、观看路径）
- color：色彩（1-2 句，主色、饱和度、冷暖关系）
- light：光影（1-2 句，明暗调性、对比、光线方向）
- focus：视觉焦点（1 句，焦点在哪里、为什么）
- negative_space：留白（1 句，低细节区域与呼吸感）
- space：空间关系（1-2 句，前中后景/纵深/平面性）
- design_language：设计语言（1-2 句，整体气质与可借鉴之处）
- suitability：是否适合 Northstar（1-2 句，首页/内页/封面/灵感参考，说明理由）
区分事实与判断：能直接看到的写「画面中…」，审美判断写「判断：…」。不要用「首先/其次/总之/希望对你有帮助」。
只返回 JSON，不要其他文字。"""


def _variant_index(text: str, modulo: int) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % max(1, modulo)


def _pct(value: float) -> str:
    return f"{round(value * 100)}%"


class HeuristicAnalyzer:
    """Explainable analysis from measured pixels; no invented semantics."""

    source_name = "heuristic"

    def analyze(self, card: ImageCard) -> dict[str, str]:
        f = card.features
        palette = card.palette or f.get("palette") or []
        top = palette[0] if palette else {"name": "中性色", "hex": "#808080", "share": 0}
        second = palette[1] if len(palette) > 1 else top
        variant = _variant_index(card.candidate.source_id, 3)

        brightness = float(f.get("brightness", 0.5))
        contrast = float(f.get("contrast", 0.2))
        saturation = float(f.get("saturation", 0.3))
        edge = float(f.get("edge_density", 0.05))
        negative = float(f.get("negative_space", 0.3))
        symmetry = float(f.get("symmetry", 0.5))
        aspect = float(f.get("aspect", 1.0))
        orientation = str(f.get("orientation", "方形"))
        focal = str(f.get("focal_position", "中心"))
        warm = float(f.get("warm_share", 0))
        cool = float(f.get("cool_share", 0))

        if saturation < 0.2:
            sat_text = "低饱和、克制"
        elif saturation < 0.42:
            sat_text = "中等饱和"
        else:
            sat_text = "饱和度偏高、色彩存在感强"

        if warm - cool > 0.15:
            temperature = "偏暖"
        elif cool - warm > 0.15:
            temperature = "偏冷"
        else:
            temperature = "冷暖接近平衡"

        color = (
            f"主色为{top['name']}（{top['hex']}，约 {_pct(float(top.get('share', 0)))}），"
            f"辅以{second['name']}（{second['hex']}）。整体{sat_text}，{temperature}。"
        )

        if brightness < 0.34:
            tone = "低调画面，暗部占比高"
        elif brightness > 0.66:
            tone = "高调画面，整体明亮"
        else:
            tone = "中间调画面"
        if contrast > 0.22:
            contrast_text = "明暗跨度较大，层次感强"
        elif contrast < 0.12:
            contrast_text = "光线平缓，反差被压低"
        else:
            contrast_text = "明暗关系温和"
        light = f"{tone}；{contrast_text}。"

        if focal == "中心":
            composition = "视觉重心居中，秩序稳定，画面张力相对克制。"
        else:
            composition = f"视觉重心落在{focal}，接近三分构图，观看入口比较明确。"
        if symmetry > 0.86:
            composition += "左右结构接近对称，带来秩序感。"
        elif variant == 0:
            composition += "非对称布局让画面更松弛。"

        if edge > 0.12:
            detail = "细节密度高，信息量集中在画面内部"
        elif edge < 0.05:
            detail = "细节克制，形体以大面积块面为主"
        else:
            detail = "细节密度适中"
        focus = f"{detail}；焦点位于{focal}。"

        if negative > 0.45:
            space_text = "大面积低细节区域，留白充足，呼吸感强"
        elif negative > 0.25:
            space_text = "留白适中，主体与背景之间有缓冲"
        else:
            space_text = "信息密度偏高，留白较少"
        negative_space = f"{space_text}（低细节区域约 {_pct(negative)}）。"

        space = f"{orientation}画幅（{f.get('width')}×{f.get('height')}）"
        if aspect > 1.35:
            space += "，横向展开适合叙事性场景。"
        elif aspect < 0.8:
            space += "，竖向比例更贴近手机阅读。"
        else:
            space += "，比例接近方构图，主体关系集中。"

        if saturation < 0.32 and contrast < 0.24 and negative > 0.28:
            design = "低饱和、低反差、留白充足，接近编辑型知识媒体的视觉语言。"
        elif contrast > 0.25:
            design = "高反差与明确的明暗结构，带有研究型封面的力量感。"
        elif warm > cool + 0.15:
            design = "暖色占据主导，气质更柔软，适合叙事与人文内容。"
        else:
            design = "色彩与明暗都较克制，适合作为信息密度较高的内页视觉。"

        if aspect >= 1.2 and negative >= 0.3 and saturation <= 0.5:
            suitability = (
                "适合作为 Northstar 首页大图或专题封面：横向构图能给标题留出空间，"
                "低饱和也不会压过文字；仍需真机检查标题叠压后的可读性。"
            )
        elif aspect < 1.0:
            suitability = "竖向画幅更适合手机内页或卡片配图；不建议直接做首页主视觉。"
        else:
            suitability = "可作为首页备选，建议在真机上预览标题叠压与裁切效果。"

        return {
            "composition": composition,
            "color": color,
            "light": light,
            "focus": focus,
            "negative_space": negative_space,
            "space": space,
            "design_language": design,
            "suitability": suitability,
        }


class OllamaAnalyzer:
    source_name = "ollama"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                response = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                response.raise_for_status()
                models = response.json().get("models") or []
                names = {m.get("name", "").split(":")[0] for m in models}
                return self.settings.ollama_model.split(":")[0] in names
        except Exception:  # noqa: BLE001 - optional provider
            return False

    async def analyze(self, card: ImageCard, image_path: Path) -> dict[str, str] | None:
        try:
            raw = image_path.read_bytes()
            payload = {
                "model": self.settings.ollama_model,
                "prompt": VLM_PROMPT,
                "images": [base64.b64encode(raw).decode("ascii")],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.3, "num_predict": 500},
            }
            async with httpx.AsyncClient(timeout=180) as client:
                response = await client.post(
                    f"{self.settings.ollama_base_url}/api/generate", json=payload
                )
                response.raise_for_status()
                text = (response.json().get("response") or "").strip()
            data = _parse_json_object(text)
            return _clean_analysis(data) if data else None
        except Exception as exc:  # noqa: BLE001 - fall back to heuristic
            log.warning("ollama analysis failed: %s", exc)
            return None


class OpenAICompatibleAnalyzer:
    source_name = "openai"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def available(self) -> bool:
        return bool(
            self.settings.vision_base_url
            and self.settings.vision_api_key
            and self.settings.vision_model
        )

    async def analyze(self, card: ImageCard, image_path: Path) -> dict[str, str] | None:
        if not self.available:
            return None
        try:
            raw = image_path.read_bytes()
            data_url = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
            payload = {
                "model": self.settings.vision_model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": VLM_PROMPT},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    }
                ],
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
            }
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.post(
                    f"{self.settings.vision_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.vision_api_key}"},
                    json=payload,
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
            data = _parse_json_object(content)
            return _clean_analysis(data) if data else None
        except Exception as exc:  # noqa: BLE001
            log.warning("vision api analysis failed: %s", exc)
            return None


def _parse_json_object(text: str) -> dict[str, Any] | None:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None


def _clean_analysis(data: dict[str, Any]) -> dict[str, str] | None:
    cleaned: dict[str, str] = {}
    for key in ANALYSIS_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            cleaned[key] = value.strip()[:400]
    if len(cleaned) < 5:
        return None
    return cleaned


class AnalyzerChain:
    """Try configured vision providers, otherwise use explainable pixel features."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.heuristic = HeuristicAnalyzer()
        self.ollama = OllamaAnalyzer(settings)
        self.openai = OpenAICompatibleAnalyzer(settings)

    async def analyze(self, card: ImageCard, image_path: Path) -> tuple[dict[str, str], str]:
        provider = self.settings.vision_provider
        if provider in {"auto", "ollama"}:
            if await self.ollama.available():
                result = await self.ollama.analyze(card, image_path)
                if result:
                    return result, self.ollama.source_name
        if provider in {"auto", "openai"} and self.openai.available:
            result = await self.openai.analyze(card, image_path)
            if result:
                return result, self.openai.source_name
        return self.heuristic.analyze(card), self.heuristic.source_name
