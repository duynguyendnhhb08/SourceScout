from __future__ import annotations

import asyncio
import hashlib
import re

import httpx
from bs4 import BeautifulSoup

from ..models import AppSettings, QueryItem, SourceItem
from .web_search import web_search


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


async def _enrich_x_oembed(client: httpx.AsyncClient, item: SourceItem) -> None:
    try:
        resp = await client.get(
            "https://publish.twitter.com/oembed",
            params={"url": item.url, "omit_script": "true", "dnt": "true"},
            timeout=5.0,
        )
        if resp.status_code != 200:
            return
        data = resp.json()
        if data.get("author_name"):
            handle = item.author or ""
            item.author = f"{data['author_name']} ({handle})" if handle else data["author_name"]
        if data.get("author_url"):
            item.author_url = data["author_url"]
        html = data.get("html") or ""
        if html:
            soup = BeautifulSoup(html, "html.parser")
            p_tag = soup.find("p")
            if p_tag:
                tweet_text = p_tag.get_text(" ", strip=True)
                if tweet_text and len(tweet_text) > 10:
                    item.snippet = tweet_text[:280]
                    if len(item.title) < 20 or " on X:" in item.title or " on Twitter:" in item.title:
                        item.title = tweet_text[:115] + ("..." if len(tweet_text) > 115 else "")
    except Exception:
        return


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
            short_q = " ".join(q.query.split()[:5])
            search_q = f"site:x.com {short_q}"
            rows, warn = await web_search(
                search_q,
                settings,
                max_results=max(per_query * 2, 8),
                include_domains=["x.com", "twitter.com"],
            )
            if warn and not warnings:
                warnings.append(f"X (Twitter): {warn}")

            items: list[SourceItem] = []
            seen: set[str] = set()
            for r in rows:
                norm = _normalize_x_url(r.get("href", ""))
                if not norm:
                    continue
                clean_url, author, status_id = norm
                if clean_url in seen:
                    continue
                seen.add(clean_url)

                title = (r.get("title") or "").strip()
                title = re.sub(r"\s*/\s*X\s*$", "", title, flags=re.IGNORECASE).strip()
                if not title:
                    title = f"Post on X by {author}"

                items.append(
                    SourceItem(
                        id=_make_id(clean_url),
                        platform="x",
                        match_type=q.match_type,
                        title=title,
                        url=clean_url,
                        thumbnail=r.get("image"),
                        author=author,
                        author_url=f"https://x.com/{author.lstrip('@')}" if author else None,
                        published=r.get("date"),
                        snippet=(r.get("body") or "")[:260] or None,
                        match_reason=q.reason,
                        matched_query=q.query,
                        scene_index=q.scene_index,
                        scene_text=q.scene_text,
                        is_short=False,
                        embed_url=f"https://twitframe.com/show?url={clean_url}",
                        source_engine=r.get("engine", "Web Index"),
                    )
                )
                if len(items) >= per_query:
                    break
            return items

    batches = await asyncio.gather(*(run_one(q) for q in queries), return_exceptions=True)
    for b in batches:
        if isinstance(b, list):
            results.extend(b)

    # Enrich up to 12 X posts via official publish.twitter.com oEmbed API
    to_enrich = results[:12]
    if to_enrich:
        async with httpx.AsyncClient(
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        ) as client:
            await asyncio.gather(*(_enrich_x_oembed(client, it) for it in to_enrich), return_exceptions=True)

    return results, warnings
