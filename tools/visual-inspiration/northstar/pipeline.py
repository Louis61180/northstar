from __future__ import annotations

import asyncio
import logging
import os
import random
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageOps

from .analyzer import AnalyzerChain
from .config import Settings
from .features import analyze_pixels, dhash_for, hamming_distance
from .jsonstore import JsonStore, utc_now
from .models import ImageCandidate, ImageCard, SessionState
from .sources import (
    USER_AGENT,
    build_sources,
    fetch_theme_candidates,
    health_report,
    is_public_image_url,
    reset_health,
)
from .themes import CURATION_SLOTS, THEMES, THEME_BY_KEY, Theme, theme_names

log = logging.getLogger(__name__)


CHINA_TZ = timezone(timedelta(hours=8))


def china_date() -> str:
    # QQ users are in UTC+8; keep the displayed date stable.
    return datetime.now(CHINA_TZ).strftime("%Y-%m-%d")


class VisualInspirationService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.store = JsonStore(settings.data_dir / "state.json")
        self.sources = build_sources(settings)
        self.analyzer = AnalyzerChain(settings)
        self.last_health: dict[str, Any] = {}

    async def generate(self, openid: str, count: int | None = None) -> SessionState:
        reset_health()
        count = min(count or self.settings.card_count, 8)
        seen_keys = self.store.seen_keys(self.settings.seen_days)
        recent_phashes = self.store.recent_phashes(self.settings.seen_days)

        cards: list[ImageCard] = []
        batch_phashes: list[str] = []
        used_themes: list[Theme] = []

        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(self.settings.http_timeout, connect=15),
            follow_redirects=True,
        ) as client:
            # 五幕剧：空间与光影 -> 几何与材质 -> 排版与信息 -> 经典与时间 -> 宏大与未知
            for slot_label, theme_keys in CURATION_SLOTS:
                if len(cards) >= count:
                    break
                for theme_key in theme_keys:
                    theme = THEME_BY_KEY[theme_key]
                    card = await self._select_for_theme(
                        client, theme, seen_keys, recent_phashes + batch_phashes
                    )
                    if card:
                        card.slot_label = slot_label
                        cards.append(card)
                        used_themes.append(theme)
                        batch_phashes.append(card.features.get("phash", ""))
                        seen_keys.add(card.candidate.key)
                        break

            # 某个来源临时不可用时，用剩余领域补位；不跳过、不造假。
            if len(cards) < count:
                tried = {t.key for t in used_themes}
                for theme in THEMES:
                    if len(cards) >= count:
                        break
                    if theme.key in tried:
                        continue
                    tried.add(theme.key)
                    card = await self._select_for_theme(
                        client, theme, seen_keys, recent_phashes + batch_phashes
                    )
                    if card:
                        card.slot_label = f"补充·{theme.name}"
                        cards.append(card)
                        used_themes.append(theme)
                        batch_phashes.append(card.features.get("phash", ""))
                        seen_keys.add(card.candidate.key)

        now = utc_now()
        session = SessionState(
            id=f"s-{int(time.time())}-{secrets.token_hex(3)}",
            openid=openid,
            created_at=now,
            updated_at=now,
            cards=cards,
            pending_index=0,
            last_index=0,
            themes=[t.key for t in used_themes],
        )
        self.store.save_session(session)
        self.last_health = health_report()
        log.info(
            "generated %s cards for openid=%s themes=%s",
            len(cards),
            _mask(openid),
            ",".join(session.themes),
        )
        return session

    async def _select_for_theme(
        self,
        client: httpx.AsyncClient,
        theme: Theme,
        seen_keys: set[str],
        phash_blocklist: list[str],
    ) -> ImageCard | None:
        try:
            candidates = await fetch_theme_candidates(client, self.sources, theme, limit=8)
        except Exception as exc:  # noqa: BLE001
            log.warning("theme %s fetch failed: %s", theme.key, exc)
            return None

        candidates = [
            c
            for c in candidates
            if c.key not in seen_keys and is_public_image_url(c.image_url)
        ]
        random.shuffle(candidates)
        candidates.sort(key=self._score, reverse=True)

        for candidate in candidates:
            path: Path | None = None
            try:
                path = await self._download(client, candidate)
                phash = dhash_for(path)
                if any(hamming_distance(phash, other) <= 6 for other in phash_blocklist if other):
                    path.unlink(missing_ok=True)
                    log.info("skip near-duplicate %s", candidate.key)
                    continue
                card = await self._make_card(candidate, path, phash)
                self.store.remember_image(candidate, phash)
                self.store.touch_seen(candidate)
                return card
            except Exception as exc:  # noqa: BLE001 - try the next candidate
                log.warning("candidate failed %s: %s", candidate.key, exc)
                if path:
                    path.unlink(missing_ok=True)
                await asyncio.sleep(0.2)
        return None

    @staticmethod
    def _score(candidate: ImageCandidate) -> float:
        score = 0.0
        longest = max(candidate.width, candidate.height, 0)
        if longest >= 1600:
            score += 3
        elif longest >= 1000:
            score += 2
        if candidate.width and candidate.height:
            aspect = candidate.width / candidate.height
            if 1.15 <= aspect <= 2.1:
                score += 2
            elif 0.7 <= aspect < 0.95:
                score += 0.5
        if candidate.public_domain:
            score += 0.5
        if candidate.page_url:
            score += 0.4
        if candidate.license_name:
            score += 0.4
        if candidate.author and candidate.author != "Unknown":
            score += 0.4
        return score + random.random() * 0.35

    async def _download(self, client: httpx.AsyncClient, candidate: ImageCandidate) -> Path:
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", candidate.source_id)[:80]
        destination = self.settings.image_dir / f"{candidate.source}_{safe_id}.jpg"
        if destination.exists() and destination.stat().st_size > 1024:
            try:
                with Image.open(destination) as existing:
                    existing.verify()
                return destination
            except Exception:  # noqa: BLE001 - corrupt cache entry
                destination.unlink(missing_ok=True)

        temp = destination.with_suffix(".part")
        total = 0
        async with client.stream("GET", candidate.image_url) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if not content_type.startswith("image/"):
                raise ValueError(f"not an image: {content_type}")
            with temp.open("wb") as handle:
                async for chunk in response.aiter_bytes(64 * 1024):
                    total += len(chunk)
                    if total > self.settings.max_image_bytes:
                        raise ValueError("image exceeds MAX_IMAGE_BYTES")
                    handle.write(chunk)

        try:
            with Image.open(temp) as image:
                image.load()
                image = ImageOps.exif_transpose(image)
                if image.mode in {"RGBA", "LA", "P"}:
                    background = Image.new("RGB", image.size, (255, 255, 255))
                    rgba = image.convert("RGBA")
                    background.paste(rgba, mask=rgba.split()[-1])
                    image = background
                else:
                    image = image.convert("RGB")
                image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                image.save(destination, "JPEG", quality=90, optimize=True)
        finally:
            temp.unlink(missing_ok=True)

        if candidate.source == "unsplash":
            await self._mark_unsplash_download(client, candidate)
        return destination

    async def _mark_unsplash_download(
        self, client: httpx.AsyncClient, candidate: ImageCandidate
    ) -> None:
        location = (candidate.raw or {}).get("download_location")
        if not location or not self.settings.unsplash_access_key:
            return
        try:
            await client.get(
                location,
                headers={
                    "Authorization": f"Client-ID {self.settings.unsplash_access_key}"
                },
            )
        except Exception:  # noqa: BLE001 - attribution ping is best effort
            pass

    async def _make_card(
        self, candidate: ImageCandidate, path: Path, phash: str
    ) -> ImageCard:
        features = analyze_pixels(path)
        features["phash"] = phash
        cached = self.store.get_analysis(candidate.source, candidate.source_id)
        now = utc_now()
        card = ImageCard(
            candidate=candidate,
            local_path=str(path),
            palette=features.get("palette", []),
            features=features,
            analysis={},
            analysis_source="pending",
            fetched_at=now,
        )
        if cached:
            card.analysis, card.analysis_source = cached
        else:
            analysis, source_name = await self.analyzer.analyze(card, path)
            card.analysis = analysis
            card.analysis_source = source_name
            self.store.save_analysis(candidate.source, candidate.source_id, analysis, source_name)
        return card

    def latest_session(self, openid: str) -> SessionState | None:
        return self.store.latest_session(openid)

    def theme_label(self, session: SessionState) -> str:
        return theme_names(session.themes)


def _mask(value: str) -> str:
    if not value:
        return "(empty)"
    if len(value) <= 8:
        return value[:2] + "***"
    return value[:4] + "***" + value[-2:]
