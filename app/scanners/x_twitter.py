from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..models import AppSettings, QueryItem, SourceItem
from .web_search import DEFAULT_HEADERS, web_search

_RT_SEM = asyncio.Semaphore(3)

X_SPAM_SIGNALS = (
    "#pr", "pr:", "amazon.co.jp", "amzn.to", "楽天room", "アフィリエイト",
    "副業", "稼ぐ", "フォロバ", "相互フォロー", "クーポン", "プレゼント企画",
    "無料配布", "line登録", "公式line", "投資案件", "仮想通貨無料",
)


def _is_spam_tweet(text: str) -> bool:
    low = (text or "").lower()
    return any(s in low for s in X_SPAM_SIGNALS)


def _make_id(url: str) -> str:
    return f"x_{hashlib.md5(url.encode('utf-8')).hexdigest()[:10]}"


def _normalize_x_url(raw_url: str) -> tuple[str, str | None, str | None] | None:
    """Return (canonical_x_url, @handle, status_id) for X/Twitter status posts."""
    if not raw_url:
        return None
    low = raw_url.lower()
    if "x.com/" not in low and "twitter.com/" not in low:
        return None

    clean = raw_url.split("?")[0].rstrip("/")
    m = re.search(r"(?:x\.com|twitter\.com)/([A-Za-z0-9_]+)/status/(\d+)", clean, flags=re.IGNORECASE)
    if m:
        user, status_id = m.group(1), m.group(2)
        if user.lower() in ("i", "intent", "search", "explore", "hashtag"):
            return None
        return f"https://x.com/{user}/status/{status_id}", f"@{user}", status_id

    return None


def _clean_realtime_text(raw: str) -> str:
    if not raw:
        return ""
    txt = raw.replace("\tSTART\t", "").replace("\tEND\t", "")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _compact_x_query(query: str) -> str:
    # Strip YouTube-only words while preserving sharp Japanese incident/shock terms
    noise = {"4k", "b-roll", "broll", "footage", "映像", "街並み"}
    parts = [w for w in query.split() if w.lower() not in noise]
    chosen = parts[:3] if parts else query.split()[:3]
    return " ".join(chosen)


async def _fetch_realtime_entries(query_str: str) -> list[dict[str, Any]]:
    async with _RT_SEM:
        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True, headers=DEFAULT_HEADERS) as client:
            resp = await client.get(
                "https://search.yahoo.co.jp/realtime/search",
                params={"p": query_str},
            )
            resp.raise_for_status()
            html = resp.text

    soup = BeautifulSoup(html, "html.parser")
    nd = soup.find("script", id="__NEXT_DATA__")
    if not nd or not nd.string:
        return []

    data = json.loads(nd.string)
    page_data = data.get("props", {}).get("pageProps", {}).get("pageData", {})
    return page_data.get("timeline", {}).get("entry", []) if isinstance(page_data, dict) else []


async def _scan_yahoo_realtime_x(q: QueryItem, per_query: int) -> list[SourceItem]:
    """Fetch live Japanese X/Twitter posts via Yahoo! Japan Realtime Search with smart 2-keyword fallback."""
    compact_q = _compact_x_query(q.query)
    if not compact_q:
        return []

    entries = await _fetch_realtime_entries(compact_q)
    used_q = compact_q

    # If 3-word phrase was too narrow, try sharp 2-word pairs anchored to the main subject (never drop to 1 generic word!)
    if not entries and q.core_keywords and len(q.core_keywords) >= 2:
        anchor = q.core_keywords[0]
        for second in q.core_keywords[1:5]:
            if len(second) > 6:
                continue
            q2 = f"{anchor} {second}"
            if q2 == compact_q:
                continue
            entries = await _fetch_realtime_entries(q2)
            if entries:
                used_q = q2
                break

    if not entries:
        return []
    compact_q = used_q

    # Score & rank entries: video > photo > high-engagement > shocking eyewitness keywords
    shock_kw = ("衝撃", "瞬間", "現場", "迷惑", "炎上", "怒り", "悲鳴", "ヤバい", "逮捕", "ドラレコ", "防犯カメラ", "大混乱", "高騰")

    def entry_priority(e: dict[str, Any]) -> tuple[int, int, int, int]:
        body = str(e.get("displayTextBody") or "")
        media = e.get("media") or []
        has_video = any(str(m.get("type", "")).lower() in ("video", "animated_gif", "movie") for m in media if isinstance(m, dict))
        has_media = len(media) > 0
        eng = int(e.get("likesCount") or 0) + int(e.get("rtCount") or 0) * 2
        shock_hits = sum(1 for k in shock_kw if k in body)
        return (2 if has_video else (1 if has_media else 0), min(eng, 50000), shock_hits, len(body))

    ranked_entries = sorted(entries, key=entry_priority, reverse=True)

    out: list[SourceItem] = []
    seen: set[str] = set()
    for e in ranked_entries:
        norm = _normalize_x_url(str(e.get("url") or ""))
        if not norm:
            continue
        clean_url, handle, _ = norm
        if clean_url in seen:
            continue

        body = _clean_realtime_text(str(e.get("displayTextBody") or e.get("displayText") or ""))
        if not body or len(body) < 12 or _is_spam_tweet(body):
            continue
        seen.add(clean_url)

        name = str(e.get("name") or "").strip()
        author = f"{name} ({handle})" if (name and handle) else (name or handle)

        # Extract real thumbnail from Yahoo Realtime media CDN
        thumb = None
        has_video = False
        media_list = e.get("media") or []
        for m in media_list:
            if not isinstance(m, dict):
                continue
            mtype = str(m.get("type") or "").lower()
            if mtype in ("video", "animated_gif", "movie"):
                has_video = True
            item_obj = m.get("item") if isinstance(m.get("item"), dict) else {}
            cand = item_obj.get("thumbnailImageUrl") or item_obj.get("mediaUrl")
            if cand and str(cand).startswith("http"):
                thumb = str(cand)
                break

        created_ts = e.get("createdAt")
        pub_str = None
        if isinstance(created_ts, (int, float)) and created_ts > 0:
            try:
                pub_str = datetime.fromtimestamp(created_ts, tz=timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                pass

        likes = int(e.get("likesCount") or 0)
        rts = int(e.get("rtCount") or 0)
        eng_hint = likes + rts * 2

        title = body[:115] + ("..." if len(body) > 115 else "")
        if has_video:
            title = f"[VIDEO] {title}"

        out.append(
            SourceItem(
                id=_make_id(clean_url),
                platform="x",
                match_type=q.match_type,
                title=title,
                url=clean_url,
                thumbnail=thumb,
                author=author,
                author_url=f"https://x.com/{handle.lstrip('@')}" if handle else None,
                views=eng_hint if eng_hint > 0 else None,
                views_text=f"{likes}♥ {rts}RT" if (likes or rts) else None,
                published=pub_str,
                snippet=body[:280],
                match_reason=q.reason,
                matched_query=compact_q,
                core_keywords=q.core_keywords,
                global_keywords=q.global_keywords,
                scene_index=q.scene_index,
                scene_text=q.scene_text,
                is_short=has_video,
                embed_url=f"https://twitframe.com/show?url={clean_url}",
                source_engine="Yahoo! Realtime X (Free)",
            )
        )
        if len(out) >= per_query:
            break
    return out


async def scan_x(
    queries: list[QueryItem],
    settings: AppSettings,
    per_query: int = 5,
) -> tuple[list[SourceItem], list[str]]:
    warnings: list[str] = []
    results: list[SourceItem] = []
    sem = asyncio.Semaphore(3)

    async def run_one(q: QueryItem) -> list[SourceItem]:
        async with sem:
            items: list[SourceItem] = []
            seen: set[str] = set()

            # 1. If user explicitly configured Serper/Tavily, run those first
            if settings.serper_api_key.strip() or settings.tavily_api_key.strip():
                short_q = _compact_x_query(q.query)
                rows, _ = await web_search(
                    f"site:x.com {short_q}",
                    settings,
                    max_results=max(per_query * 2, 8),
                    include_domains=["x.com", "twitter.com"],
                )
                for r in rows:
                    norm = _normalize_x_url(r.get("href", ""))
                    if not norm:
                        continue
                    clean_url, author, _ = norm
                    if clean_url in seen:
                        continue
                    seen.add(clean_url)
                    title = re.sub(r"\s*/\s*X\s*$", "", (r.get("title") or "").strip(), flags=re.IGNORECASE)
                    items.append(
                        SourceItem(
                            id=_make_id(clean_url),
                            platform="x",
                            match_type=q.match_type,
                            title=title or f"Post on X by {author}",
                            url=clean_url,
                            thumbnail=r.get("image"),
                            author=author,
                            author_url=f"https://x.com/{author.lstrip('@')}" if author else None,
                            published=r.get("date"),
                            snippet=(r.get("body") or "")[:260] or None,
                            match_reason=q.reason,
                            matched_query=short_q,
                            core_keywords=q.core_keywords,
                            global_keywords=q.global_keywords,
                            scene_index=q.scene_index,
                            scene_text=q.scene_text,
                            embed_url=f"https://twitframe.com/show?url={clean_url}",
                            source_engine=r.get("engine", "Search API"),
                        )
                    )
                    if len(items) >= per_query:
                        return items

            # 2. Primary Free Engine: Yahoo! Japan Realtime Search (live X posts + media thumbnails!)
            try:
                rt_items = await _scan_yahoo_realtime_x(q, per_query=per_query)
                for it in rt_items:
                    if it.url not in seen:
                        seen.add(it.url)
                        items.append(it)
            except Exception as exc:
                if not warnings:
                    warnings.append(f"X Realtime tạm lỗi ({type(exc).__name__}), đã chuyển sang Yahoo! Web.")

            # 3. Only hit Yahoo! Web Search if Realtime returned 0 results (keeps traffic light & avoids 429)
            if not items:
                short_q = _compact_x_query(q.query)
                rows, _ = await web_search(f"site:x.com {short_q}", settings, max_results=per_query * 2)
                for r in rows:
                    norm = _normalize_x_url(r.get("href", ""))
                    if not norm:
                        continue
                    clean_url, author, _ = norm
                    if clean_url in seen:
                        continue
                    seen.add(clean_url)
                    title = re.sub(r"\s*/\s*X\s*$", "", (r.get("title") or "").strip(), flags=re.IGNORECASE)
                    items.append(
                        SourceItem(
                            id=_make_id(clean_url),
                            platform="x",
                            match_type=q.match_type,
                            title=title or f"Post on X by {author}",
                            url=clean_url,
                            thumbnail=r.get("image"),
                            author=author,
                            author_url=f"https://x.com/{author.lstrip('@')}" if author else None,
                            published=r.get("date"),
                            snippet=(r.get("body") or "")[:260] or None,
                            match_reason=q.reason,
                            matched_query=short_q,
                            core_keywords=q.core_keywords,
                            global_keywords=q.global_keywords,
                            scene_index=q.scene_index,
                            scene_text=q.scene_text,
                            embed_url=f"https://twitframe.com/show?url={clean_url}",
                            source_engine=r.get("engine", "Yahoo! Japan Search"),
                        )
                    )
                    if len(items) >= per_query:
                        break

            return items

    batches = await asyncio.gather(*(run_one(q) for q in queries), return_exceptions=True)
    for b in batches:
        if isinstance(b, list):
            results.extend(b)

    return results, warnings
