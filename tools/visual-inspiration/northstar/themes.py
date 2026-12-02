from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    queries: dict[str, list[str]] = field(default_factory=dict)
    source_order: tuple[str, ...] = ()


THEMES: tuple[Theme, ...] = (
    Theme(
        key="nature",
        name="自然风景",
        queries={
            "unsplash": ["mountain landscape", "forest fog", "ocean waves", "aurora", "starry sky"],
            "nasa": ["earth", "aurora", "mountain", "earth observation", "clouds", "ocean"],
            "met": ["landscape", "seascape"],
        },
        source_order=("unsplash", "nasa", "met"),
    ),
    Theme(
        key="architecture",
        name="建筑设计",
        queries={
            "unsplash": ["modern architecture", "brutalist building", "interior design", "cityscape"],
            "met": ["architecture", "interior"],
            "nasa": ["cleanroom", "launch pad", "observatory", "vehicle assembly building"],
        },
        source_order=("unsplash", "met", "nasa"),
    ),
    Theme(
        key="graphic",
        name="平面设计",
        queries={
            "met": ["poster", "print", "typography"],
            "unsplash": ["graphic design poster", "typography"],
        },
        source_order=("met", "unsplash"),
    ),
    Theme(
        key="photography",
        name="摄影艺术",
        queries={
            "met": ["photograph", "portrait"],
            "unsplash": ["portrait photography", "still life", "street photography", "light and shadow"],
        },
        source_order=("met", "unsplash"),
    ),
    Theme(
        key="industrial",
        name="工业设计",
        queries={
            "met": ["chair", "furniture", "vessel", "ceramic"],
            "unsplash": ["industrial design", "furniture design", "product design"],
        },
        source_order=("met", "unsplash"),
    ),
    Theme(
        key="art",
        name="艺术作品",
        queries={
            "met": ["painting", "sculpture", "drawing"],
            "unsplash": ["fine art", "sculpture"],
        },
        source_order=("met", "unsplash"),
    ),
    Theme(
        key="science",
        name="科学视觉",
        queries={
            "nasa": ["nebula", "galaxy", "earth", "spacecraft", "aurora", "hubble", "star cluster",
                     "saturn", "jupiter", "mars rover", "pillars of creation", "andromeda"],
            "unsplash": ["astronomy", "microscopy", "science"],
            "met": ["celestial"],
        },
        source_order=("nasa", "unsplash", "met"),
    ),
    Theme(
        key="dataviz",
        name="信息可视化",
        queries={
            "met": ["map", "diagram", "chart"],
            "unsplash": ["data visualization", "chart", "infographic"],
            "nasa": ["infographic", "mission patch", "diagram", "apollo"],
        },
        source_order=("met", "unsplash", "nasa"),
    ),
)

THEME_BY_KEY = {theme.key: theme for theme in THEMES}

# 「五幕剧」策展节奏（NS-VIS-01）：顺序固定，每组给一个首选领域和一个备选。
CURATION_SLOTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("空间与光影", ("nature", "photography")),
    ("几何与材质", ("architecture", "industrial")),
    ("排版与信息", ("graphic", "dataviz")),
    ("经典与时间", ("art",)),
    ("宏大与未知", ("science",)),
)


def pick_themes(cursor: int, count: int) -> tuple[list[Theme], int]:
    """Rotate through all themes without repeating inside one batch."""
    count = max(1, min(count, len(THEMES)))
    start = cursor % len(THEMES)
    picked = [THEMES[(start + i) % len(THEMES)] for i in range(count)]
    return picked, (start + count) % len(THEMES)


def theme_names(themes: list[Theme] | list[str]) -> str:
    names = []
    for theme in themes:
        names.append(THEME_BY_KEY[theme].name if isinstance(theme, str) else theme.name)
    return " / ".join(names)
