from __future__ import annotations

import asyncio
import logging
import random
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import Settings
from .models import ImageCandidate
from .themes import Theme

log = logging.getLogger(__name__)

USER_AGENT = "NorthstarVisualBot/0.1 (personal learning project; local use)"
ALLOWED_IMAGE_HOSTS = {
    "images.metmuseum.org",
    "images-assets.nasa.gov",
    "images.unsplash.com",
    "plus.unsplash.com",
}
NASA_LICENSE_URL = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
UNSPLASH_LICENSE_URL = "https://unsplash.com/license"
MET_LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


class SourceError(RuntimeError):
    pass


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
            if response.status_code == 429:
                await asyncio.sleep(1.5 * (attempt + 1))
                last_error = SourceError(f"429 rate limited: {url}")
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
            client, search_url, params={"hasImages": "true", "q": query, "offset": 0, "limit": 30}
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
            )
            ids = data.get("objectIDs") or []

        random.shuffle(ids)
        results: list[ImageCandidate] = []
        for object_id in ids[: limit * 4]:
            if len(results) >= limit:
                break
            try:
                obj = await get_json(
                    client, f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}"
                )
            except SourceError:
                continue
            candidate = self._to_candidate(obj, theme)
            if candidate:
                results.append(candidate)
            await asyncio.sleep(0.15)
        return results

    def _to_candidate(self, obj: dict[str, Any], theme: Theme) -> ImageCandidate | None:
        image_url = (obj.get("primaryImageSmall") or "").strip()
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
        data = await get_json(
            client,
            "https://images-api.nasa.gov/search",
            params={"q": query, "media_type": "image", "page_size": max(10, limit * 3)},
        )
        items = ((data.get("collection") or {}).get("items") or [])[: limit * 3]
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
        for suffix in ("~medium.jpg", "~large.jpg", "~orig.jpg", "~small.jpg"):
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
        "trove": TroveSource(settings),
    }


async def fetch_theme_candidates(
    client: httpx.AsyncClient,
    sources: dict[str, Any],
    theme: Theme,
    limit: int,
) -> list[ImageCandidate]:
    """Fetch from the theme's preferred sources concurrently; failures do not block."""
    calls = []
    for name in theme.source_order:
        source = sources.get(name)
        if source is None:
            continue
        if name == "trove":
            continue
        calls.append(source.fetch(client, theme, limit))
    if not calls:
        return []
    gathered = await asyncio.gather(*calls, return_exceptions=True)
    results: list[ImageCandidate] = []
    seen_keys: set[str] = set()
    for item in gathered:
        if isinstance(item, Exception):
            log.warning("source fetch failed: %s", item)
            continue
        for candidate in item:
            if candidate.key in seen_keys:
                continue
            seen_keys.add(candidate.key)
            results.append(candidate)
    return results
