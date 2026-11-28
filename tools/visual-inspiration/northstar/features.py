from __future__ import annotations

import colorsys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageFilter, ImageStat

COLOR_NAMES: list[tuple[str, tuple[int, int, int]]] = [
    ("墨黑", (18, 18, 20)),
    ("炭灰", (58, 58, 62)),
    ("银灰", (150, 152, 156)),
    ("雾白", (224, 224, 220)),
    ("米白", (239, 232, 218)),
    ("深蓝", (24, 44, 78)),
    ("海军蓝", (28, 48, 92)),
    ("天蓝", (126, 170, 206)),
    ("青灰", (104, 128, 132)),
    ("森林绿", (42, 78, 56)),
    ("橄榄绿", (104, 112, 64)),
    ("鼠尾草绿", (158, 174, 146)),
    ("陶土橙", (176, 96, 64)),
    ("琥珀金", (196, 150, 72)),
    ("赭石", (150, 96, 52)),
    ("酒红", (96, 32, 40)),
    ("藕粉", (206, 164, 160)),
    ("紫灰", (112, 100, 124)),
    ("藏青", (32, 40, 64)),
    ("暖沙", (198, 178, 148)),
]


def _nearest_color_name(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    best_name = "中性灰"
    best_distance = 10**9
    for name, (nr, ng, nb) in COLOR_NAMES:
        distance = (r - nr) ** 2 + (g - ng) ** 2 + (b - nb) ** 2
        if distance < best_distance:
            best_distance = distance
            best_name = name
    return best_name


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _dhash(image: Image.Image, hash_size: int = 8) -> str:
    small = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(small.getdata())
    bits = 0
    index = 0
    for row in range(hash_size):
        for col in range(hash_size):
            left = pixels[row * (hash_size + 1) + col]
            right = pixels[row * (hash_size + 1) + col + 1]
            if left > right:
                bits |= 1 << index
            index += 1
    return f"{bits:016x}"


def hamming_distance(a: str, b: str) -> int:
    try:
        return (int(a, 16) ^ int(b, 16)).bit_count()
    except (TypeError, ValueError):
        return 99


def _palette(image: Image.Image, colors: int = 5) -> list[dict[str, Any]]:
    quantized = image.convert("P", palette=Image.Palette.ADAPTIVE, colors=colors)
    raw_palette = quantized.getpalette() or []
    total = image.width * image.height
    entries: list[dict[str, Any]] = []
    for count, index in quantized.getcolors(maxcolors=total) or []:
        base = index * 3
        if base + 2 >= len(raw_palette):
            continue
        rgb = (raw_palette[base], raw_palette[base + 1], raw_palette[base + 2])
        rgb = tuple(max(0, min(255, int(c))) for c in rgb)
        hue, saturation, value = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        entries.append(
            {
                "hex": _hex(rgb),
                "rgb": list(rgb),
                "share": round(count / total, 4) if total else 0,
                "name": _nearest_color_name(rgb),
                "hue": round(hue * 360, 1),
                "saturation": round(saturation, 3),
                "value": round(value, 3),
            }
        )
    entries.sort(key=lambda item: item["share"], reverse=True)
    return entries[:colors]


def _grid_stats(gray: Image.Image, cols: int, rows: int) -> list[dict[str, float]]:
    cells: list[dict[str, float]] = []
    width, height = gray.size
    for row in range(rows):
        for col in range(cols):
            box = (
                int(col * width / cols),
                int(row * height / rows),
                int((col + 1) * width / cols),
                int((row + 1) * height / rows),
            )
            cell = gray.crop(box)
            stat = ImageStat.Stat(cell)
            edge = cell.filter(ImageFilter.FIND_EDGES)
            edge_mean = ImageStat.Stat(edge).mean[0] / 255
            cells.append(
                {
                    "col": col,
                    "row": row,
                    "std": stat.stddev[0] / 255,
                    "mean": stat.mean[0] / 255,
                    "edge": edge_mean,
                }
            )
    return cells


def _position_label(col: int, row: int, cols: int, rows: int) -> str:
    horizontal = "左" if col == 0 else ("右" if col == cols - 1 else "中")
    vertical = "上" if row == 0 else ("下" if row == rows - 1 else "中")
    if horizontal == "中" and vertical == "中":
        return "中心"
    if horizontal == "中":
        return f"{vertical}方中央"
    if vertical == "中":
        return f"{horizontal}侧中央"
    return f"{horizontal}{vertical}"


def analyze_pixels(path: str | Path) -> dict[str, Any]:
    """Return deterministic, explainable visual features for one image."""
    image = Image.open(path)
    image.load()
    image = image.convert("RGB")
    width, height = image.size

    work = image.copy()
    work.thumbnail((480, 480), Image.Resampling.LANCZOS)
    gray = work.convert("L")
    stat = ImageStat.Stat(gray)
    brightness = stat.mean[0] / 255
    contrast = stat.stddev[0] / 255

    hsv = work.convert("HSV")
    saturation = ImageStat.Stat(hsv).mean[1] / 255

    palette = _palette(work, 5)
    warm_share = 0.0
    cool_share = 0.0
    for entry in palette:
        hue = entry["hue"]
        share = entry["share"]
        if entry["saturation"] < 0.08:
            continue
        if hue <= 60 or hue >= 300:
            warm_share += share
        elif 180 <= hue < 300:
            cool_share += share

    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_density = ImageStat.Stat(edges).mean[0] / 255

    grid3 = _grid_stats(gray, 3, 3)
    focal = max(grid3, key=lambda cell: cell["edge"])
    focal_label = _position_label(focal["col"], focal["row"], 3, 3)

    grid4 = _grid_stats(gray, 4, 4)
    negative_space = sum(1 for cell in grid4 if cell["std"] < 0.05) / len(grid4)

    left = gray.crop((0, 0, gray.width // 2, gray.height))
    right = gray.crop((gray.width // 2, 0, gray.width, gray.height)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if left.size != right.size:
        right = right.resize(left.size, Image.Resampling.LANCZOS)
    diff = ImageChops.difference(left, right)
    symmetry = 1 - (ImageStat.Stat(diff).mean[0] / 255)

    aspect = width / height if height else 1.0
    orientation = "横向" if aspect > 1.05 else ("竖向" if aspect < 0.95 else "方形")

    return {
        "width": width,
        "height": height,
        "aspect": round(aspect, 3),
        "orientation": orientation,
        "brightness": round(brightness, 3),
        "contrast": round(contrast, 3),
        "saturation": round(saturation, 3),
        "edge_density": round(edge_density, 4),
        "negative_space": round(negative_space, 3),
        "symmetry": round(symmetry, 3),
        "warm_share": round(warm_share, 3),
        "cool_share": round(cool_share, 3),
        "focal_position": focal_label,
        "focal_col": focal["col"],
        "focal_row": focal["row"],
        "palette": palette,
    }


def dhash_for(path: str | Path) -> str:
    image = Image.open(path)
    image.load()
    return _dhash(image)
