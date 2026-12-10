from __future__ import annotations

import asyncio
import hashlib
import re

import httpx
from bs4 import BeautifulSoup

from ..models import AppSettings, QueryItem, SourceItem
from .web_search import DEFAULT_HEADERS, web_search

_YVID_SEM = asyncio.Semaphore(2)


def _make_id(url: str) -> str:
    return f"tt_{hashlib.md5(url.encode('utf-8')).hexdigest()[:10]}"


def _normalize_tiktok_url(raw_url: str) -> tuple[str, str | None, str | None] | None:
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

    return None


def _compact_tiktok_query(q: QueryItem, max_words: int = 3) -> str:
    noise = {"4k", "b-roll", "broll", "footage", "news", "映像", "ニュース", "現場", "衝撃", "日本"}
    parts = [w for w in q.query.split() if w.lower() not in noise]
    if not parts and q.core_keywords:
        parts = list(q.core_keywords)
    chosen = parts[:max_words] if parts else q.query.split()[:max_words]
    return " ".join(chosen)


def _parse_duration_sec(dur_text: str | None) -> int | None:
    if not dur_text:
        return None
    parts = [int(p) for p in dur_text.split(":") if p.isdigit()]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return None


async def _scan_yahoo_video_tiktok(query_text: str, q: QueryItem, per_query: int) -> list[SourceItem]:
    """Primary zero-key TikTok video scanner via Yahoo! Japan Video Search (real titles, thumbnails, durations)."""
    async with _YVID_SEM:
        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True, headers=DEFAULT_HEADERS) as client:
            resp = await client.get(
                "https://search.yahoo.co.jp/video/search",
                params={"p": f"site:tiktok.com {query_text}"},
            )
            resp.raise_for_status()
            html = resp.text

    soup = BeautifulSoup(html, "html.parser")
    by_url: dict[str, dict] = {}

    for a in soup.find_all("a", href=True):
        norm = _normalize_tiktok_url(str(a["href"]))
        if not norm:
            continue
        clean_url, author, vid = norm
        rec = by_url.setdefault(
            clean_url,
            {"url": clean_url, "author": author, "vid": vid, "title": "", "thumb": None, "duration": None},
        )

        img = a.find("img")
        if img and img.get("src") and str(img["src"]).startswith("http"):
            rec["thumb"] = str(img["src"])

        raw_txt = a.get_text(" ", strip=True)
        # Strip leading raw URL if Yahoo includes it inside link text
        txt = re.sub(r"^https?://\S+\s*", "", raw_txt).strip()
        dur_m = re.search(r"\b(\d{1,2}:\d{2}(?::\d{2})?)\s*$", txt)
        if dur_m:
            rec["duration"] = dur_m.group(1)
            txt = txt[: dur_m.start()].strip()
        txt = re.sub(r"\s*[-|]\s*TikTok\s*$", "", txt, flags=re.IGNORECASE).strip()
        if txt and len(txt) > len(rec["title"]):
            rec["title"] = txt

    out: list[SourceItem] = []
    for rec in by_url.values():
        vid = rec["vid"]
        author = rec["author"]
        dur_text = rec["duration"]
        out.append(
            SourceItem(
                id=_make_id(rec["url"]),
                platform="tiktok",
                match_type=q.match_type,
                title=rec["title"] or f"TikTok video by {author}",
                url=rec["url"],
                thumbnail=rec["thumb"],
                author=author,
                author_url=f"https://www.tiktok.com/{author}" if author and author.startswith("@") else None,
                duration_sec=_parse_duration_sec(dur_text),
                duration_text=dur_text,
                match_reason=q.reason,
                matched_query=query_text,
                core_keywords=q.core_keywords,
                global_keywords=q.global_keywords,
                scene_index=q.scene_index,
                scene_text=q.scene_text,
                is_short=True,
                embed_url=f"https://www.tiktok.com/embed/v2/{vid}" if vid else None,
                source_engine="Yahoo! Video TikTok (Free)",
            )
        )
        if len(out) >= per_query:
            break
    return out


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
            short_q = _compact_tiktok_query(q, max_words=3)

            # 1. If user explicitly configured Serper/Tavily, use those first
            if settings.serper_api_key.strip() or settings.tavily_api_key.strip():
                rows, _ = await web_search(
                    f"site:tiktok.com {short_q}",
                    settings,
                    max_results=max(per_query * 3, 12),
                    include_domains=["tiktok.com"],
                )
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
                    title = re.sub(r"\s*[-|]\s*TikTok\s*$", "", (r.get("title") or "").strip(), flags=re.IGNORECASE)
                    items.append(
                        SourceItem(
                            id=_make_id(clean_url),
                            platform="tiktok",
                            match_type=q.match_type,
                            title=title or f"TikTok clip by {author}",
                            url=clean_url,
                            thumbnail=r.get("image"),
                            author=author,
                            author_url=f"https://www.tiktok.com/{author}" if author and author.startswith("@") else None,
                            published=r.get("date"),
                            snippet=(r.get("body") or "")[:220] or None,
                            match_reason=q.reason,
                            matched_query=short_q,
                            core_keywords=q.core_keywords,
                            global_keywords=q.global_keywords,
                            scene_index=q.scene_index,
                            scene_text=q.scene_text,
                            is_short=True,
                            embed_url=f"https://www.tiktok.com/embed/v2/{vid}" if vid else None,
                            source_engine=r.get("engine", "Search API"),
                        )
                    )
                    if len(items) >= per_query:
                        return items

            # 2. Primary Zero-Key Engine: Yahoo! Japan Video Search (fast, real thumbnails + durations!)
            try:
                items = await _scan_yahoo_video_tiktok(short_q, q, per_query=per_query)
                if not items and q.core_keywords and len(q.core_keywords) >= 2:
                    # Retry with sharpest 2 core keywords (e.g. "すき家 ネズミ" instead of overly specific 3-word phrase)
                    fallback_q = f"{q.core_keywords[0]} {q.core_keywords[-1] if len(q.core_keywords[1]) > 5 else q.core_keywords[1]}"
                    if fallback_q != short_q:
                        items = await _scan_yahoo_video_tiktok(fallback_q, q, per_query=per_query)
                return items
            except Exception as exc:
                if not warnings:
                    warnings.append(f"TikTok tạm lỗi ({type(exc).__name__})")
                return []

    batches = await asyncio.gather(*(run_one(q) for q in queries), return_exceptions=True)
    for b in batches:
        if isinstance(b, list):
            results.extend(b)

    return results, warnings
