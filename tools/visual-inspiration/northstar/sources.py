from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import Settings
from .models import ImageCandidate
from .themes import Theme

log = logging.getLogger(__name__)

USER_AGENT = "NorthstarVisualBot/0.1 (personal learning project; local use)"
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)
BROWSER_HEADERS = {"User-Agent": BROWSER_UA, "Accept": "application/json"}
ALLOWED_IMAGE_HOSTS = {
    "images.metmuseum.org",
    "images-assets.nasa.gov",
    "images.unsplash.com",
    "plus.unsplash.com",
    "www.artic.edu",
    "openaccess-cdn.clevelandart.org",
}
NASA_LICENSE_URL = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
UNSPLASH_LICENSE_URL = "https://unsplash.com/license"
MET_LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
AIC_LICENSE_URL = "https://www.artic.edu/open-access"
CMA_LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"

SOURCE_NAMES = ("met", "nasa", "unsplash", "aic", "cma", "trove")
HEALTH: dict[str, dict[str, Any]] = {
    name: {"ok": None, "failures": 0, "error": ""} for name in SOURCE_NAMES
}


class SourceError(RuntimeError):
    pass


def reset_health() -> None:
    for name in SOURCE_NAMES:
        HEALTH[name] = {"ok": None, "failures": 0, "error": ""}


def _mark(name: str, ok: bool, error: str = "") -> None:
    entry = HEALTH.setdefault(name, {"ok": None, "failures": 0, "error": ""})
    entry["ok"] = ok
    if not ok:
        entry["failures"] += 1
        entry["error"] = error[:300]


def health_report() -> dict[str, Any]:
    return {name: dict(entry) for name, entry in HEALTH.items()}


def is_public_image_url(url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED_IMAGE_HOSTS


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retries: int = 2,
) -> Any:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = await client.get(url, params=params, headers=headers)
            if response.status_code in (403, 429):
                await asyncio.sleep(1.5 * (attempt + 1))
                last_error = SourceError(f"{response.status_code} blocked/rate limited: {url}")
                continue
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - upstream failures are expected
            last_error = exc
            if attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))
    raise SourceError(f"request failed: {url}: {last_error}")


class MetSource:
    name = "met"
    institution = "The Metropolitan Museum of Art"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        queries = theme.queries.get(self.name, [])
        if not queries:
            return []
        query = random.choice(queries)
        search_url = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"
        data = await get_json(
            client,
            search_url,
            params={"hasImages": "true", "q": query, "offset": 0, "limit": 30},
            headers=BROWSER_HEADERS,
        )
        ids = data.get("objectIDs") or []
        if not ids:
            return []

        total = int(data.get("total") or len(ids))
        if total > 30:
            offset = random.randrange(0, min(total - 30, 400))
            data = await get_json(
                client,
                search_url,
                params={"hasImages": "true", "q": query, "offset": offset, "limit": 30},
                headers=BROWSER_HEADERS,
            )
            ids = data.get("objectIDs") or []

        random.shuffle(ids)
        results: list[ImageCandidate] = []
        for object_id in ids[: min(limit * 3, 14)]:
            if len(results) >= limit:
                break
            try:
                obj = await get_json(
                    client,
                    f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}",
                    headers=BROWSER_HEADERS,
                )
            except SourceError:
                continue
            candidate = self._to_candidate(obj, theme)
            if candidate:
                results.append(candidate)
            await asyncio.sleep(0.12)
        return results

    def _to_candidate(self, obj: dict[str, Any], theme: Theme) -> ImageCandidate | None:
        image_url = (obj.get("primaryImage") or obj.get("primaryImageSmall") or "").strip()
        if not image_url or not obj.get("isPublicDomain"):
            return None
        if image_url.startswith("http://"):
            image_url = "https://" + image_url[len("http://") :]
        if not is_public_image_url(image_url):
            return None
        title = (obj.get("title") or "").strip() or "Untitled"
        artist = (obj.get("artistDisplayName") or "").strip() or "Unknown"
        date = (obj.get("objectDate") or "").strip()
        medium = (obj.get("medium") or "").strip()
        return ImageCandidate(
            source=self.name,
            source_id=str(obj.get("objectID")),
            theme=theme.key,
            title=title,
            author=artist,
            institution=self.institution,
            page_url=f"https://www.metmuseum.org/art/collection/search/{obj.get('objectID')}",
            image_url=image_url,
            thumb_url=image_url,
            license_name="CC0 1.0 (Public Domain)",
            license_url=MET_LICENSE_URL,
            description=(obj.get("creditLine") or "").strip()[:400],
            date=date,
            medium=medium,
            department=(obj.get("department") or "").strip(),
            tags=[t.get("term", "") for t in (obj.get("tags") or []) if t.get("term")][:8],
            public_domain=True,
            raw={
                "objectID": obj.get("objectID"),
                "classification": obj.get("classification"),
                "culture": obj.get("culture"),
                "accessionNumber": obj.get("accessionNumber"),
            },
        )


class AicSource:
    """Art Institute of Chicago Open Access（CC0，免 Key）。"""

    name = "aic"
    institution = "Art Institute of Chicago"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        queries = theme.queries.get(self.name) or theme.queries.get("met", [])
        if not queries:
            return []
        query = random.choice(queries)
        data = await get_json(
            client,
            "https://api.artic.edu/api/v1/artworks/search",
            params={
                "q": query,
                "query[term][is_public_domain]": "true",
                "fields": "id,title,artist_display,image_id,thumbnail,date_display",
                "limit": max(12, limit * 3),
                "page": random.randint(1, 3),
            },
            headers=BROWSER_HEADERS,
        )
        results: list[ImageCandidate] = []
        for item in data.get("data") or []:
            if len(results) >= limit:
                break
            image_id = (item.get("image_id") or "").strip()
            if not image_id:
                continue
            thumb = item.get("thumbnail") if isinstance(item.get("thumbnail"), dict) else {}
            results.append(
                ImageCandidate(
                    source=self.name,
                    source_id=str(item.get("id") or image_id),
                    theme=theme.key,
                    title=(item.get("title") or "Untitled").strip(),
                    author=(item.get("artist_display") or "Unknown").split("\n")[0].strip()
                    or "Unknown",
                    institution=self.institution,
                    page_url=f"https://www.artic.edu/artworks/{item.get('id')}",
                    image_url=f"https://www.artic.edu/iiif/2/{image_id}/full/843,/0/default.jpg",
                    thumb_url=f"https://www.artic.edu/iiif/2/{image_id}/full/400,/0/default.jpg",
                    license_name="CC0 1.0 (Public Domain)",
                    license_url=AIC_LICENSE_URL,
                    description="",
                    date=(item.get("date_display") or "").strip(),
                    medium="Artwork",
                    department="",
                    tags=[],
                    width=int(thumb.get("width") or 0),
                    height=int(thumb.get("height") or 0),
                    public_domain=True,
                    raw={"image_id": image_id},
                )
            )
        return results


class CmaSource:
    """Cleveland Museum of Art Open Access（CC0，免 Key）。"""

    name = "cma"
    institution = "Cleveland Museum of Art"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        queries = theme.queries.get(self.name) or theme.queries.get("met", [])
        if not queries:
            return []
        query = random.choice(queries)
        data = await get_json(
            client,
            "https://openaccess-api.clevelandart.org/api/artworks/",
            params={
                "q": query,
                "has_image": 1,
                "cc0": 1,
                "limit": max(12, limit * 3),
                "skip": random.randrange(0, 200),
            },
            headers=BROWSER_HEADERS,
        )
        results: list[ImageCandidate] = []
        for item in data.get("data") or []:
            if len(results) >= limit:
                break
            images = item.get("images") or {}
            pick = images.get("print") or images.get("web") or {}
            url = (pick.get("url") or "").strip()
            if not url.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            url = url.replace("http://", "https://", 1)
            if not is_public_image_url(url):
                continue
            creators = item.get("creators") or []
            author = "Unknown"
            if creators and isinstance(creators[0], dict):
                author = (creators[0].get("description") or "Unknown").strip()
            results.append(
                ImageCandidate(
                    source=self.name,
                    source_id=str(item.get("id") or ""),
                    theme=theme.key,
                    title=(item.get("title") or "Untitled").strip(),
                    author=author,
                    institution=self.institution,
                    page_url=f"https://www.clevelandart.org/art/{item.get('id')}",
                    image_url=url,
                    thumb_url=url,
                    license_name="CC0 1.0 (Public Domain)",
                    license_url=CMA_LICENSE_URL,
                    description="",
                    date=(item.get("creation_date") or "").strip(),
                    medium="Artwork",
                    department="",
                    tags=[],
                    width=int(pick.get("width") or 0),
                    height=int(pick.get("height") or 0),
                    public_domain=True,
                    raw={"id": item.get("id")},
                )
            )
        return results


class NasaSource:
    name = "nasa"
    institution = "NASA"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        queries = theme.queries.get(self.name, [])
        if not queries:
            return []
        query = random.choice(queries)
        page_size = 24
        params = {"q": query, "media_type": "image", "page_size": page_size, "page": 1}
        data = await get_json(client, "https://images-api.nasa.gov/search", params=params)
        collection = data.get("collection") or {}
        items = collection.get("items") or []
        try:
            total = int((collection.get("metadata") or {}).get("total_hits") or len(items))
        except (TypeError, ValueError):
            total = len(items)
        max_page = max(1, min((total + page_size - 1) // page_size, 25))
        page = random.randint(1, max_page)
        if page > 1:
            data = await get_json(
                client, "https://images-api.nasa.gov/search", params={**params, "page": page}
            )
            items = ((data.get("collection") or {}).get("items") or [])
        random.shuffle(items)
        items = items[: max(12, limit * 4)]
        results: list[ImageCandidate] = []
        for item in items:
            if len(results) >= limit:
                break
            candidate = await self._to_candidate(client, item, theme)
            if candidate:
                results.append(candidate)
            await asyncio.sleep(0.1)
        return results

    async def _to_candidate(
        self, client: httpx.AsyncClient, item: dict[str, Any], theme: Theme
    ) -> ImageCandidate | None:
        entries = item.get("data") or []
        if not entries:
            return None
        meta = entries[0]
        nasa_id = meta.get("nasa_id")
        if not nasa_id:
            return None
        collection_url = item.get("href") or f"https://images-api.nasa.gov/asset/{nasa_id}"
        try:
            assets = await get_json(client, collection_url)
        except SourceError:
            return None
        if not isinstance(assets, list):
            return None
        image_url = self._pick_asset(assets)
        if not image_url:
            return None
        thumb = ""
        if item.get("links"):
            thumb = (item["links"][0].get("href") or "").strip()
            if thumb.startswith("http://"):
                thumb = "https://" + thumb[len("http://") :]
        author = (
            meta.get("secondary_creator")
            or meta.get("photographer")
            or meta.get("center")
            or "NASA"
        )
        return ImageCandidate(
            source=self.name,
            source_id=str(nasa_id),
            theme=theme.key,
            title=(meta.get("title") or "").strip() or "NASA Image",
            author=str(author).strip(),
            institution=self.institution,
            page_url=f"https://images.nasa.gov/details/{nasa_id}",
            image_url=image_url,
            thumb_url=thumb if is_public_image_url(thumb) else image_url,
            license_name="NASA Media Usage Guidelines",
            license_url=NASA_LICENSE_URL,
            description=(meta.get("description") or "").strip()[:400],
            date=(meta.get("date_created") or "").strip()[:10],
            medium="",
            department=(meta.get("center") or "").strip(),
            tags=[k for k in (meta.get("keywords") or []) if isinstance(k, str)][:8],
            public_domain=True,
            raw={"nasa_id": nasa_id, "center": meta.get("center")},
        )

    @staticmethod
    def _pick_asset(assets: list[Any]) -> str:
        urls: list[str] = []
        for entry in assets:
            if isinstance(entry, str):
                urls.append(entry)
            elif isinstance(entry, dict) and entry.get("href"):
                urls.append(str(entry["href"]))
        urls = [u.replace("http://", "https://", 1) for u in urls if u.lower().endswith((".jpg", ".jpeg", ".png"))]
        for suffix in ("~large.jpg", "~orig.jpg", "~medium.jpg", "~small.jpg"):
            for url in urls:
                if suffix in url and is_public_image_url(url):
                    return url
        for url in urls:
            if is_public_image_url(url):
                return url
        return ""


class UnsplashSource:
    name = "unsplash"
    institution = "Unsplash"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def available(self) -> bool:
        return bool(self.settings.unsplash_access_key)

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        if not self.available:
            return []
        queries = theme.queries.get(self.name, [])
        if not queries:
            return []
        query = random.choice(queries)
        data = await get_json(
            client,
            "https://api.unsplash.com/search/photos",
            params={
                "query": query,
                "per_page": max(5, limit * 2),
                "page": 1,
                "orientation": "landscape",
                "content_filter": "high",
            },
            headers={"Authorization": f"Client-ID {self.settings.unsplash_access_key}"},
        )
        results: list[ImageCandidate] = []
        for photo in (data.get("results") or [])[:limit]:
            candidate = self._to_candidate(photo, theme)
            if candidate:
                results.append(candidate)
        return results

    def _to_candidate(self, photo: dict[str, Any], theme: Theme) -> ImageCandidate | None:
        urls = photo.get("urls") or {}
        image_url = (urls.get("regular") or urls.get("full") or "").strip()
        if not image_url:
            return None
        if image_url.startswith("http://"):
            image_url = "https://" + image_url[len("http://") :]
        if not is_public_image_url(image_url):
            return None
        user = photo.get("user") or {}
        links = photo.get("links") or {}
        return ImageCandidate(
            source=self.name,
            source_id=str(photo.get("id")),
            theme=theme.key,
            title=(photo.get("description") or photo.get("alt_description") or "Untitled").strip()[:160],
            author=(user.get("name") or "Unknown").strip(),
            institution=self.institution,
            page_url=(links.get("html") or "").strip(),
            image_url=image_url,
            thumb_url=(urls.get("small") or image_url).strip(),
            license_name="Unsplash License",
            license_url=UNSPLASH_LICENSE_URL,
            description=(photo.get("alt_description") or photo.get("description") or "").strip()[:400],
            date=(photo.get("created_at") or "").strip()[:10],
            medium="Photography",
            department="",
            tags=[],
            width=int(photo.get("width") or 0),
            height=int(photo.get("height") or 0),
            public_domain=False,
            raw={"download_location": links.get("download_location", "")},
        )


class TroveSource:
    """Trove Pictures has no public API and its terms forbid automated extraction.

    We keep the source slot for manual links only; automated fetches return no
    candidates rather than scraping the site.
    """

    name = "trove"
    institution = "Trove"
    available = False
    reason = "Trove Pictures 无公开 API，且条款禁止自动化抓取；仅支持手动链接。"

    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch(
        self, client: httpx.AsyncClient, theme: Theme, limit: int
    ) -> list[ImageCandidate]:
        return []


def build_sources(settings: Settings) -> dict[str, Any]:
    return {
        "met": MetSource(settings),
        "nasa": NasaSource(settings),
        "unsplash": UnsplashSource(settings),
        "aic": AicSource(settings),
        "cma": CmaSource(settings),
        "trove": TroveSource(settings),
    }


FALLBACK_SOURCES = ("aic", "cma")


async def _fetch_named(
    client: httpx.AsyncClient,
    sources: dict[str, Any],
    names: list[str],
    theme: Theme,
    limit: int,
) -> list[ImageCandidate]:
    names = [name for name in names if name in sources and name != "trove"]
    if not names:
        return []
    gathered = await asyncio.gather(
        *(sources[name].fetch(client, theme, limit) for name in names),
        return_exceptions=True,
    )
    results: list[ImageCandidate] = []
    for name, item in zip(names, gathered):
        if isinstance(item, Exception):
            log.warning("source %s fetch failed: %s", name, item)
            _mark(name, False, f"{type(item).__name__}: {item}")
            continue
        _mark(name, True)
        results.extend(item)
    return results


async def fetch_theme_candidates(
    client: httpx.AsyncClient,
    sources: dict[str, Any],
    theme: Theme,
    limit: int,
) -> list[ImageCandidate]:
    """先查主题首选源；候选不足时自动混入 AIC / CMA 博物馆替补源。"""
    preferred = list(theme.source_order)
    results = await _fetch_named(client, sources, preferred, theme, limit)
    seen_keys = {candidate.key for candidate in results}
    if len(results) < limit:
        fallback = [name for name in FALLBACK_SOURCES if name not in preferred]
        extra = await _fetch_named(client, sources, fallback, theme, limit)
        for candidate in extra:
            if candidate.key in seen_keys:
                continue
            seen_keys.add(candidate.key)
            results.append(candidate)
    return results


async def selftest(settings: Settings) -> dict[str, Any]:
    """逐个源做一次真实的取图 + 下载检查，供每日自检使用。"""
    from .themes import THEME_BY_KEY

    reset_health()
    theme_for = {
        "met": "art",
        "nasa": "science",
        "unsplash": "photography",
        "aic": "art",
        "cma": "art",
    }
    results: dict[str, Any] = {}
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(settings.http_timeout, connect=15),
        follow_redirects=True,
    ) as client:
        for name, source in build_sources(settings).items():
            if name == "trove":
                results[name] = {"ok": False, "error": "无公开 API，仅支持手动链接"}
                continue
            if name == "unsplash" and not getattr(source, "available", True):
                results[name] = {"ok": False, "error": "未配置 UNSPLASH_ACCESS_KEY"}
                continue
            theme = THEME_BY_KEY[theme_for.get(name, "art")]
            started = time.monotonic()
            try:
                candidates = await source.fetch(client, theme, limit=1)
                entry: dict[str, Any] = {
                    "ok": bool(candidates),
                    "candidates": len(candidates),
                    "ms": int((time.monotonic() - started) * 1000),
                }
                if candidates:
                    response = await client.get(candidates[0].image_url)
                    content_type = response.headers.get("content-type", "")
                    entry["image_http"] = response.status_code
                    entry["image_type"] = content_type
                    entry["ok"] = response.status_code == 200 and content_type.startswith(
                        "image/"
                    )
                results[name] = entry
            except Exception as exc:  # noqa: BLE001 - selftest reports, never raises
                results[name] = {
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}"[:300],
                    "ms": int((time.monotonic() - started) * 1000),
                }
    core_ok = all(results.get(name, {}).get("ok") for name in ("met", "nasa", "aic", "cma"))
    if settings.unsplash_access_key:
        core_ok = core_ok and results.get("unsplash", {}).get("ok", False)
    return {"ok": core_ok, "sources": results}
