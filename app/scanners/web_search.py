from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup

from ..models import AppSettings

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}

_YJP_SEM = asyncio.Semaphore(1)


async def _search_serper(query: str, max_results: int, api_key: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": max(max_results, 10), "gl": "jp", "hl": "ja"},
        )
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in data.get("organic", [])[:max_results]:
        out.append(
            {
                "title": item.get("title", ""),
                "href": item.get("link", ""),
                "body": item.get("snippet", ""),
                "date": item.get("date"),
                "image": item.get("imageUrl"),
                "engine": "Serper.dev (Google)",
            }
        )
    return out


async def _search_tavily(
    query: str,
    max_results: int,
    api_key: str,
    include_domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {
        "api_key": api_key,
        "query": query,
        "max_results": max_results,
        "search_depth": "basic",
    }
    if include_domains:
        payload["include_domains"] = include_domains
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post("https://api.tavily.com/search", json=payload)
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in data.get("results", [])[:max_results]:
        out.append(
            {
                "title": item.get("title", ""),
                "href": item.get("url", ""),
                "body": item.get("content", ""),
                "date": item.get("published_date"),
                "image": None,
                "engine": "Tavily Search",
            }
        )
    return out


async def search_yahoo_japan_web(query: str, max_results: int = 10) -> list[dict[str, Any]]:
    """Fast, reliable zero-key search via Yahoo! Japan Web Search with polite pacing & retry."""
    html = ""
    async with _YJP_SEM:
        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True, headers=DEFAULT_HEADERS) as client:
            for attempt in range(2):
                resp = await client.get(
                    "https://search.yahoo.co.jp/search",
                    params={"p": query, "ei": "UTF-8"},
                )
                if resp.status_code in (429, 500, 502, 503) and attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                resp.raise_for_status()
                html = resp.text
                break
        await asyncio.sleep(0.35)

    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    for card in soup.select("div.sw-CardBase, div.Algo"):
        a = card.find("a", href=True)
        if not a:
            continue
        href = unquote(str(a["href"]).strip())
        if not href.startswith("http") or "yahoo.co.jp" in href.lower():
            continue
        norm_key = href.split("?")[0].rstrip("/").lower()
        if norm_key in seen:
            continue
        seen.add(norm_key)

        h3 = card.find("h3")
        title = (h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)).strip()
        p = card.find("p")
        body = p.get_text(" ", strip=True) if p else ""

        out.append(
            {
                "title": title,
                "href": href,
                "body": body,
                "date": None,
                "image": None,
                "engine": "Yahoo! Japan Search",
            }
        )
        if len(out) >= max_results:
            break

    # Fallback regex link extraction in case markup changes slightly
    if not out:
        for m in re.finditer(r"https?://(?:www\.)?(?:tiktok\.com|x\.com|twitter\.com)/[^\"'<>\s]+", html):
            href = unquote(m.group(0))
            norm_key = href.split("?")[0].rstrip("/").lower()
            if norm_key in seen:
                continue
            seen.add(norm_key)
            out.append(
                {
                    "title": "",
                    "href": href,
                    "body": "",
                    "date": None,
                    "image": None,
                    "engine": "Yahoo! Japan Search",
                }
            )
            if len(out) >= max_results:
                break

    return out


async def web_search(
    query: str,
    settings: AppSettings,
    max_results: int = 10,
    include_domains: list[str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Unified resilient search: Serper -> Tavily -> Yahoo! Japan Web Search (Free)."""
    if settings.serper_api_key.strip():
        try:
            res = await _search_serper(query, max_results, settings.serper_api_key.strip())
            if res:
                return res, None
        except Exception:
            pass

    if settings.tavily_api_key.strip():
        try:
            res = await _search_tavily(query, max_results, settings.tavily_api_key.strip(), include_domains)
            if res:
                return res, None
        except Exception:
            pass

    try:
        res = await search_yahoo_japan_web(query, max_results=max_results)
        return res, None
    except Exception as exc:
        return [], f"Lỗi kết nối Yahoo! Japan Search ({type(exc).__name__})"
