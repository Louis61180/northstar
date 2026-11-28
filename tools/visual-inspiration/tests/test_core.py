from __future__ import annotations

from pathlib import Path

from PIL import Image

from northstar.features import analyze_pixels, dhash_for, hamming_distance
from northstar.followup import answer_followup
from northstar.jsonstore import JsonStore
from northstar.models import ImageCandidate, ImageCard, SessionState
from northstar.qq_format import format_analysis_chunks
from northstar.qq_bot import _is_continue, _is_trigger


def make_card(source_id: str = "1", index: int = 0) -> ImageCard:
    candidate = ImageCandidate(
        source="met",
        source_id=source_id,
        theme="art",
        title="Test Work",
        author="Test Artist",
        institution="The Metropolitan Museum of Art",
        page_url=f"https://www.metmuseum.org/art/collection/search/{source_id}",
        image_url="https://images.metmuseum.org/test.jpg",
        license_name="CC0 1.0",
    )
    analysis = {
        "composition": "视觉重心居中。",
        "color": "主色为暖沙（#C8B89D）。",
        "light": "中间调。",
        "focus": "焦点位于中心。",
        "negative_space": "留白适中。",
        "space": "横向画幅。",
        "design_language": "克制的编辑型视觉。",
        "suitability": "适合作为内页配图。",
    }
    return ImageCard(
        candidate=candidate,
        local_path="",
        palette=[{"hex": "#C8B89D", "name": "暖沙", "share": 0.4}],
        features={
            "width": 1200,
            "height": 800,
            "aspect": 1.5,
            "orientation": "横向",
            "brightness": 0.5,
            "contrast": 0.18,
            "saturation": 0.25,
            "negative_space": 0.35,
            "focal_position": "中心",
            "phash": "0f0f0f0f0f0f0f0f",
        },
        analysis=analysis,
        analysis_source="heuristic",
        fetched_at="2026-11-27T00:00:00+00:00",
        slot_label="经典与时间",
    )


def test_features_from_synthetic_images(tmp_path: Path):
    solid = tmp_path / "solid.png"
    Image.new("RGB", (200, 120), (240, 240, 240)).save(solid)
    features = analyze_pixels(solid)
    assert features["width"] == 200
    assert features["height"] == 120
    assert features["orientation"] == "横向"
    assert features["saturation"] < 0.1
    assert len(features["palette"]) >= 1
    assert len(dhash_for(solid)) == 16

    checker = tmp_path / "checker.png"
    image = Image.new("RGB", (200, 200))
    pixels = image.load()
    for y in range(200):
        for x in range(200):
            value = 255 if (x // 10 + y // 10) % 2 else 0
            pixels[x, y] = (value, value, value)
    image.save(checker)
    checker_features = analyze_pixels(checker)
    assert checker_features["edge_density"] > features["edge_density"]
    assert hamming_distance("ffffffffffffffff", "ffffffffffffffff") == 0


def test_json_store_dedupe_and_session(tmp_path: Path):
    store = JsonStore(tmp_path / "state.json")
    card = make_card("42")
    store.remember_image(card.candidate, "abc")
    assert "met:42" in store.seen_keys(30)
    assert store.recent_phashes(30) == ["abc"]
    assert store.mark_message_once("m1") is True
    assert store.mark_message_once("m1") is False

    session = SessionState(
        id="s1",
        openid="u1",
        created_at="2026-11-27T00:00:00+00:00",
        updated_at="2026-11-27T00:00:00+00:00",
        cards=[card],
        themes=["art"],
    )
    store.save_session(session)
    loaded = store.latest_session("u1")
    assert loaded is not None
    assert loaded.cards[0].candidate.source_id == "42"


def test_followup_commands(tmp_path: Path):
    cards = [make_card("1"), make_card("2")]
    session = SessionState(
        id="s1",
        openid="u1",
        created_at="",
        updated_at="",
        cards=cards,
        themes=["art"],
    )
    assert "第 2 张" in answer_followup(session, "2")
    assert "迁移到 Northstar" in answer_followup(session, "借鉴 1")
    favorites = tmp_path / "favorites.json"
    answer = answer_followup(session, "收藏 1", favorites)
    assert "已存入本地灵感库" in answer
    assert favorites.exists()
    again = answer_followup(session, "收藏 1", favorites)
    assert "已经在灵感库里" in again


def test_format_and_triggers():
    cards = [make_card(str(i)) for i in range(5)]
    chunks = format_analysis_chunks(cards)
    assert any("NORTHSTAR CURATOR" in chunk for chunk in chunks)
    text = "\n".join(chunks)
    assert "[01/05]" in text and "[05/05]" in text
    assert all(len(chunk) < 4000 for chunk in chunks)
    assert _is_trigger("开启今日视觉灵感")
    assert not _is_trigger("今天天气")
    assert _is_continue("继续")
    assert not _is_continue("继续分析第二张图的构图和配色")
