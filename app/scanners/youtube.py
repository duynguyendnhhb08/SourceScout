from __future__ import annotations

import asyncio
import hashlib
import re
from typing import Any

import httpx
import yt_dlp

from ..models import AppSettings, QueryItem, SourceItem
from ..scorer import format_duration, format_views


def _make_id(prefix: str, url: str) -> str:
    return f"{prefix}_{hashlib.md5(url.encode('utf-8')).hexdigest()[:10]}"


def _parse_iso_duration(iso_dur: str) -> int | None:
    if not iso_dur:
        return None
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_dur)
    if not m:
        return None
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return h * 3600 + mi * 60 + s


async def _search_youtube_api(q: QueryItem, max_results: int, api_key: str) -> list[SourceItem]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": q.query,
                "type": "video",
                "maxResults": max_results,
                "key": api_key,
            },
        )
        r.raise_for_status()
        data = r.json()

        items_raw = data.get("items", [])
        video_ids = [it["id"]["videoId"] for it in items_raw if it.get("id", {}).get("videoId")]
        stats_map: dict[str, dict[str, Any]] = {}
        if video_ids:
            vr = await client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={
                    "part": "contentDetails,statistics",
                    "id": ",".join(video_ids),
                    "key": api_key,
                },
            )
            if vr.status_code == 200:
                for vit in vr.json().get("items", []):
                    stats_map[vit["id"]] = vit

    results: list[SourceItem] = []
    for it in items_raw:
        vid = it.get("id", {}).get("videoId")
        if not vid:
            continue
        sn = it.get("snippet", {})
        meta = stats_map.get(vid, {})
        dur_sec = _parse_iso_duration(meta.get("contentDetails", {}).get("duration", ""))
        views_raw = meta.get("statistics", {}).get("viewCount")
        views = int(views_raw) if views_raw and str(views_raw).isdigit() else None
        url = f"https://www.youtube.com/watch?v={vid}"
        thumbs = sn.get("thumbnails", {})
        thumb = (
            thumbs.get("high", {}).get("url")
            or thumbs.get("medium", {}).get("url")
            or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        )
        results.append(
            SourceItem(
                id=_make_id("yt", url),
                platform="youtube",
                match_type=q.match_type,
                title=sn.get("title", "YouTube Video"),
                url=url,
                thumbnail=thumb,
                author=sn.get("channelTitle"),
                author_url=f"https://www.youtube.com/channel/{sn.get('channelId')}" if sn.get("channelId") else None,
                duration_sec=dur_sec,
                duration_text=format_duration(dur_sec),
                views=views,
                views_text=format_views(views),
                published=(sn.get("publishedAt") or "")[:10] or None,
                snippet=sn.get("description", "")[:220] or None,
                match_reason=q.reason,
                matched_query=q.query,
                core_keywords=q.core_keywords,
                global_keywords=q.global_keywords,
                scene_index=q.scene_index,
                scene_text=q.scene_text,
                is_short=bool(dur_sec is not None and dur_sec <= 62),
                embed_url=f"https://www.youtube.com/embed/{vid}",
                source_engine="YouTube Data API v3",
            )
        )
    return results


def _ytdlp_search_sync(query: str, max_results: int) -> list[dict[str, Any]]:
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "socket_timeout": 12,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f"ytsearch{max_results}:{query}", download=False)
    if not info:
        return []
    return list(info.get("entries") or [])


async def scan_youtube(
    queries: list[QueryItem],
    settings: AppSettings,
    per_query: int = 5,
) -> tuple[list[SourceItem], list[str]]:
    warnings: list[str] = []
    results: list[SourceItem] = []
    sem = asyncio.Semaphore(3)

    async def run_one(q: QueryItem) -> list[SourceItem]:
        async with sem:
            if settings.youtube_api_key.strip():
                try:
                    return await _search_youtube_api(q, per_query, settings.youtube_api_key.strip())
                except Exception as exc:
                    warnings.append(f"YouTube API fallback sang yt-dlp: {str(exc)[:80]}")
            try:
                entries = await asyncio.wait_for(
                    asyncio.to_thread(_ytdlp_search_sync, q.query, per_query),
                    timeout=18.0,
                )
            except Exception as exc:
                warnings.append(f"YouTube scan lỗi với '{q.query}': {type(exc).__name__}")
                return []

            out: list[SourceItem] = []
            for e in entries:
                if not e:
                    continue
                vid = e.get("id")
                raw_url = e.get("url") or e.get("webpage_url") or ""
                if vid and len(str(vid)) == 11:
                    url = f"https://www.youtube.com/watch?v={vid}"
                    embed = f"https://www.youtube.com/embed/{vid}"
                    default_thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                elif raw_url.startswith("http"):
                    url = raw_url
                    embed = None
                    default_thumb = None
                else:
                    continue

                thumbs = e.get("thumbnails") or []
                thumb = default_thumb
                if thumbs and isinstance(thumbs, list):
                    best = thumbs[-1]
                    if isinstance(best, dict) and best.get("url"):
                        thumb = best["url"]

                dur_raw = e.get("duration")
                dur_sec = int(dur_raw) if isinstance(dur_raw, (int, float)) else None
                views_raw = e.get("view_count")
                views = int(views_raw) if isinstance(views_raw, (int, float)) else None

                is_short = "/shorts/" in raw_url or bool(dur_sec is not None and 0 < dur_sec <= 62)

                out.append(
                    SourceItem(
                        id=_make_id("yt", url),
                        platform="youtube",
                        match_type=q.match_type,
                        title=e.get("title") or "YouTube Video",
                        url=url,
                        thumbnail=thumb,
                        author=e.get("channel") or e.get("uploader"),
                        author_url=e.get("channel_url") or e.get("uploader_url"),
                        duration_sec=dur_sec,
                        duration_text=format_duration(dur_sec),
                        views=views,
                        views_text=format_views(views),
                        published=e.get("upload_date"),
                        snippet=e.get("description")[:200] if isinstance(e.get("description"), str) else None,
                        match_reason=q.reason,
                        matched_query=q.query,
                        core_keywords=q.core_keywords,
                        global_keywords=q.global_keywords,
                        scene_index=q.scene_index,
                        scene_text=q.scene_text,
                        is_short=is_short,
                        embed_url=embed,
                        source_engine="yt-dlp (Free)",
                    )
                )
            return out

    batches = await asyncio.gather(*(run_one(q) for q in queries), return_exceptions=True)
    for b in batches:
        if isinstance(b, list):
            results.extend(b)
    return results, warnings
