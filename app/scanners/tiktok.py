from __future__ import annotations

import asyncio
import hashlib
import re

import httpx

from ..models import AppSettings, QueryItem, SourceItem
from .web_search import DEFAULT_HEADERS, web_search


def _make_id(url: str) -> str:
    return f"tt_{hashlib.md5(url.encode('utf-8')).hexdigest()[:10]}"


def _normalize_tiktok_url(raw_url: str) -> tuple[str, str | None, str | None] | None:
    """Return (clean_url, author_handle, video_id) for TikTok video/photo/discover links."""
    if not raw_url or "tiktok.com" not in raw_url.lower():
        return None
    clean = raw_url.split("?")[0].rstrip("/")

    m = re.search(r"tiktok\.com/@([^/]+)/video/(\d+)", clean, flags=re.IGNORECASE)
    if m:
        handle, vid = m.group(1), m.group(2)
        return f"https://www.tiktok.com/@{handle}/video/{vid}", f"@{handle}", vid

    m2 = re.search(r"tiktok\.com/@([^/]+)/photo/(\d+)", clean, flags=re.IGNORECASE)
    if m2:
        handle, vid = m2.group(1), m2.group(2)
        return f"https://www.tiktok.com/@{handle}/photo/{vid}", f"@{handle}", vid

    if "/discover/" in clean.lower() or "/tag/" in clean.lower():
        return clean, "TikTok Discover", None

    return None


def _compact_tiktok_query(query: str) -> str:
    noise = {"4k", "b-roll", "broll", "footage", "news", "映像", "ニュース"}
    parts = [w for w in query.split() if w.lower() not in noise]
    chosen = parts[:3] if parts else query.split()[:3]
    return " ".join(chosen)


async def _enrich_tiktok_oembed(client: httpx.AsyncClient, item: SourceItem) -> None:
    if "/video/" not in item.url:
        return
    try:
        resp = await client.get(
            "https://www.tiktok.com/oembed",
            params={"url": item.url},
            timeout=6.0,
        )
        if resp.status_code != 200:
            return
        data = resp.json()
        if data.get("thumbnail_url"):
            item.thumbnail = data["thumbnail_url"]
        if data.get("title") and len(data["title"].strip()) > 3:
            item.title = data["title"].strip()
        if data.get("author_name"):
            item.author = data["author_name"]
        if data.get("author_url"):
            item.author_url = data["author_url"]
    except Exception:
        return


async def scan_tiktok(
    queries: list[QueryItem],
    settings: AppSettings,
    per_query: int = 5,
) -> tuple[list[SourceItem], list[str]]:
    warnings: list[str] = []
    results: list[SourceItem] = []
    sem = asyncio.Semaphore(3)

    async def run_one(q: QueryItem) -> list[SourceItem]:
        async with sem:
            short_q = _compact_tiktok_query(q.query)
            search_q = f"site:tiktok.com {short_q}"
            rows, warn = await web_search(
                search_q,
                settings,
                max_results=max(per_query * 3, 12),
                include_domains=["tiktok.com"],
            )
            if warn and not warnings:
                warnings.append(f"TikTok: {warn}")

            items: list[SourceItem] = []
            seen: set[str] = set()
            for r in rows:
                norm = _normalize_tiktok_url(r.get("href", ""))
                if not norm:
                    continue
                clean_url, author, vid = norm
                if clean_url in seen:
                    continue
                seen.add(clean_url)

                title = (r.get("title") or "").strip()
                title = re.sub(r"\s*[-|]\s*TikTok\s*$", "", title, flags=re.IGNORECASE).strip()
                if not title:
                    title = f"TikTok clip by {author or 'creator'}"

                embed_url = f"https://www.tiktok.com/embed/v2/{vid}" if vid else None
                author_url = f"https://www.tiktok.com/{author}" if author and author.startswith("@") else None

                items.append(
                    SourceItem(
                        id=_make_id(clean_url),
                        platform="tiktok",
                        match_type=q.match_type,
                        title=title,
                        url=clean_url,
                        thumbnail=r.get("image"),
                        author=author,
                        author_url=author_url,
                        published=r.get("date"),
                        snippet=(r.get("body") or "")[:220] or None,
                        match_reason=q.reason,
                        matched_query=short_q,
                        scene_index=q.scene_index,
                        scene_text=q.scene_text,
                        is_short=True,
                        embed_url=embed_url,
                        source_engine=r.get("engine", "Yahoo! Japan Search"),
                    )
                )

            # Prefer actual /video/ clips; drop generic /discover/ hub pages when real posts exist
            real_posts = [x for x in items if "/video/" in x.url or "/photo/" in x.url]
            chosen_items = real_posts if real_posts else items
            chosen_items.sort(key=lambda x: 0 if "/video/" in x.url else 1)
            return chosen_items[:per_query]

    batches = await asyncio.gather(*(run_one(q) for q in queries), return_exceptions=True)
    for b in batches:
        if isinstance(b, list):
            results.extend(b)

    # Enrich TikTok video clips concurrently via official TikTok oEmbed API for real HD thumbnails
    video_items = [it for it in results if "/video/" in it.url and not it.thumbnail][:18]
    if video_items:
        async with httpx.AsyncClient(headers=DEFAULT_HEADERS) as client:
            await asyncio.gather(*(_enrich_tiktok_oembed(client, it) for it in video_items), return_exceptions=True)

    return results, warnings
