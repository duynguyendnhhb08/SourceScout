from __future__ import annotations

import asyncio
from typing import Any

import httpx
from ddgs import DDGS

from ..models import AppSettings


async def _search_serper(query: str, max_results: int, api_key: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": max(max_results, 10)},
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


async def _search_tavily(query: str, max_results: int, api_key: str, include_domains: list[str] | None = None) -> list[dict[str, Any]]:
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


_DDGS_LOCK = asyncio.Lock()


def _search_ddgs_sync(query: str, max_results: int) -> list[dict[str, Any]]:
    ddgs = DDGS(timeout=12)
    rows = ddgs.text(query, max_results=max_results)
    out: list[dict[str, Any]] = []
    for r in rows or []:
        href = r.get("href") or r.get("link") or ""
        if not href.startswith("http"):
            continue
        out.append(
            {
                "title": r.get("title", ""),
                "href": href,
                "body": r.get("body") or r.get("snippet") or "",
                "date": None,
                "image": None,
                "engine": "Web Index (Free)",
            }
        )
    return out


async def web_search(
    query: str,
    settings: AppSettings,
    max_results: int = 8,
    include_domains: list[str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Unified resilient search: Serper -> Tavily -> Free DDGS."""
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
        async with _DDGS_LOCK:
            res = await asyncio.wait_for(
                asyncio.to_thread(_search_ddgs_sync, query, max_results),
                timeout=14.0,
            )
            await asyncio.sleep(0.35)
        return res, None
    except Exception as exc:
        return [], f"Free web index tạm giới hạn ({type(exc).__name__}). Gợi ý: gắn Serper/Tavily key miễn phí trong Settings để quét sâu TikTok & X."
