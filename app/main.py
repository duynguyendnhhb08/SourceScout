from __future__ import annotations

import asyncio
import csv
import io
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .analyzer import analyze_content
from .models import (
    AppSettings,
    QueryItem,
    ScenePlan,
    SearchRequest,
    SearchResponse,
    ShortlistExportRequest,
    SourceItem,
)
from .paths import get_bundle_dir, is_frozen
from .scanners.tiktok import scan_tiktok
from .scanners.x_twitter import scan_x
from .scanners.youtube import scan_youtube
from .scorer import score_and_deduplicate
from .storage import (
    append_history,
    get_public_settings,
    load_history,
    load_settings,
    save_settings,
)
from .updater import UPDATE_STATE, check_for_update, download_and_apply_update
from .version import APP_VERSION, GITHUB_REPO

BASE_DIR = get_bundle_dir()
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="SourceScout API", version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health() -> dict[str, Any]:
    s = load_settings()
    ai_active = (
        (s.ai_provider == "gemini" and bool(s.gemini_api_key.strip()))
        or (s.ai_provider == "openai_compat" and bool(s.openai_api_key.strip() or "localhost" in s.openai_base_url or "127.0.0.1" in s.openai_base_url))
    )
    return {
        "status": "ok",
        "version": APP_VERSION,
        "is_frozen": is_frozen(),
        "github_repo": GITHUB_REPO,
        "auto_update": s.auto_update,
        "ai_active": ai_active,
        "ai_provider": s.ai_provider,
        "boosters": {
            "serper": bool(s.serper_api_key.strip()),
            "tavily": bool(s.tavily_api_key.strip()),
            "youtube_api": bool(s.youtube_api_key.strip()),
        },
    }


@app.get("/api/update/check")
async def update_check_api() -> dict[str, Any]:
    return await check_for_update(timeout=8.0)


@app.get("/api/update/status")
async def update_status_api() -> dict[str, Any]:
    return UPDATE_STATE


@app.post("/api/update/apply")
async def update_apply_api() -> dict[str, Any]:
    if UPDATE_STATE.get("status") in ("downloading", "verifying", "applying"):
        return {"ok": True, "message": UPDATE_STATE.get("message", "Đang cập nhật...")}
    info = await check_for_update(timeout=10.0)
    if info.get("error"):
        return {"ok": False, "message": info["error"]}
    if not info.get("update_available"):
        return {"ok": False, "message": f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION})."}
    if not info.get("download_url"):
        return {
            "ok": False,
            "message": "Bản Release mới chưa đính kèm file SourceScout.exe.",
            "release_url": info.get("release_url"),
        }
    return await download_and_apply_update(
        download_url=info["download_url"],
        latest_version=info["latest_version"],
        sha256_url=info.get("sha256_url"),
    )


@app.get("/api/settings")
async def get_settings_api() -> dict[str, Any]:
    return get_public_settings(load_settings())


@app.post("/api/settings")
async def update_settings_api(payload: dict[str, Any]) -> dict[str, Any]:
    current = load_settings().model_dump()
    secret_fields = (
        "gemini_api_key",
        "openai_api_key",
        "serper_api_key",
        "tavily_api_key",
        "youtube_api_key",
    )
    for k, v in payload.items():
        if k in secret_fields:
            if payload.get(f"clear_{k}"):
                current[k] = ""
            elif isinstance(v, str) and v.strip():
                current[k] = v.strip()
        elif k in current:
            current[k] = v

    saved = save_settings(AppSettings(**current))
    return get_public_settings(saved)


@app.post("/api/analyze")
async def analyze_api(req: SearchRequest) -> dict[str, Any]:
    settings = load_settings()
    understanding, scenes, mode_used, warnings = await analyze_content(
        content=req.content,
        settings=settings,
        include_substitutes=req.include_substitutes,
        split_scenes=req.split_scenes,
        language_mode=req.language_mode,
        japan_only=req.japan_only,
        prefer_jp_news=req.prefer_jp_news,
        raw_shock_mode=req.raw_shock_mode,
    )
    return {
        "mode_used": mode_used,
        "understanding": understanding.model_dump(),
        "scenes": [s.model_dump() for s in scenes],
        "warnings": warnings,
    }


@app.post("/api/search", response_model=SearchResponse)
async def search_api(req: SearchRequest) -> SearchResponse:
    t0 = time.perf_counter()
    settings = load_settings()
    warnings: list[str] = []
    understanding = req.custom_understanding

    if req.custom_scenes:
        scenes = req.custom_scenes
        mode_used = "Tìm theo Bản đọc hiểu & từ khóa đã duyệt"
    elif req.custom_queries:
        by_scene: dict[int, ScenePlan] = {}
        for q in req.custom_queries:
            sp = by_scene.setdefault(
                q.scene_index,
                ScenePlan(
                    scene_index=q.scene_index,
                    scene_text=q.scene_text or req.content[:140],
                    visual_theme=f"Đoạn tin {q.scene_index + 1} (Tùy chỉnh)",
                    extracted_keywords=q.core_keywords,
                ),
            )
            if q.match_type == "direct":
                sp.direct_queries.append(q)
            else:
                sp.substitute_queries.append(q)
        scenes = [by_scene[k] for k in sorted(by_scene.keys())]
        mode_used = "Tìm theo bộ từ khóa tùy chỉnh"
    else:
        understanding, scenes, mode_used, an_warnings = await analyze_content(
            content=req.content,
            settings=settings,
            include_substitutes=req.include_substitutes,
            split_scenes=req.split_scenes,
            language_mode=req.language_mode,
            japan_only=req.japan_only,
            prefer_jp_news=req.prefer_jp_news,
            raw_shock_mode=req.raw_shock_mode,
        )
        warnings.extend(an_warnings)

    depth_cfg = {
        "fast": {"max_direct": 1, "max_sub": 1, "per_query": 4},
        "standard": {"max_direct": 2, "max_sub": 2, "per_query": 5},
        "deep": {"max_direct": 3, "max_sub": 3, "per_query": 7},
    }[req.depth]

    active_queries: list[QueryItem] = []
    for sp in scenes:
        active_queries.extend(sp.direct_queries[: depth_cfg["max_direct"]])
        if req.include_substitutes:
            active_queries.extend(sp.substitute_queries[: depth_cfg["max_sub"]])

    if not active_queries:
        raise HTTPException(status_code=400, detail="Không trích xuất được truy vấn hợp lệ từ nội dung.")

    tasks = []
    if "youtube" in req.platforms:
        tasks.append(scan_youtube(active_queries, settings, per_query=depth_cfg["per_query"]))
    if "tiktok" in req.platforms:
        tasks.append(scan_tiktok(active_queries, settings, per_query=depth_cfg["per_query"]))
    if "x" in req.platforms:
        tasks.append(scan_x(active_queries, settings, per_query=depth_cfg["per_query"]))

    raw_items: list[SourceItem] = []
    scanner_outputs = await asyncio.gather(*tasks, return_exceptions=True)
    for out in scanner_outputs:
        if isinstance(out, Exception):
            warnings.append(f"Lỗi scanner: {type(out).__name__}: {str(out)[:90]}")
            continue
        items_part, warn_part = out
        raw_items.extend(items_part)
        warnings.extend(warn_part)

    ranked = score_and_deduplicate(
        raw_items,
        japan_only=req.japan_only,
        prefer_jp_news=req.prefer_jp_news,
        raw_shock_mode=req.raw_shock_mode,
    )
    elapsed = round(time.perf_counter() - t0, 2)

    stats = {
        "total": len(ranked),
        "elapsed_sec": elapsed,
        "by_platform": {
            "youtube": sum(1 for x in ranked if x.platform == "youtube"),
            "tiktok": sum(1 for x in ranked if x.platform == "tiktok"),
            "x": sum(1 for x in ranked if x.platform == "x"),
        },
        "by_match_type": {
            "direct": sum(1 for x in ranked if x.match_type == "direct"),
            "substitute": sum(1 for x in ranked if x.match_type == "substitute"),
        },
        "jp_news_channels": sum(1 for x in ranked if x.is_japan_news_channel),
        "raw_shock_count": sum(1 for x in ranked if x.is_raw_shock),
        "queries_executed": len(active_queries),
    }

    # Deduplicate warnings while preserving order
    unique_warnings = list(dict.fromkeys(warnings))[:6]

    session_id = uuid.uuid4().hex[:10]
    created_at = datetime.now(timezone.utc).isoformat()
    response = SearchResponse(
        session_id=session_id,
        created_at=created_at,
        mode_used=mode_used,
        content=req.content,
        understanding=understanding,
        scenes=scenes,
        results=ranked,
        stats=stats,
        warnings=unique_warnings,
    )

    append_history(
        {
            "session_id": session_id,
            "created_at": created_at,
            "content_preview": req.content.strip()[:120],
            "mode_used": mode_used,
            "stats": stats,
            "response": response.model_dump(),
        }
    )
    return response


@app.get("/api/history")
async def history_api() -> list[dict[str, Any]]:
    items = load_history()
    return [
        {
            "session_id": it.get("session_id"),
            "created_at": it.get("created_at"),
            "content_preview": it.get("content_preview"),
            "mode_used": it.get("mode_used"),
            "stats": it.get("stats"),
        }
        for it in items
    ]


@app.get("/api/history/{session_id}")
async def history_detail_api(session_id: str) -> dict[str, Any]:
    for it in load_history():
        if it.get("session_id") == session_id and it.get("response"):
            return it["response"]
    raise HTTPException(status_code=404, detail="Không tìm thấy phiên tìm kiếm.")


@app.post("/api/export")
async def export_api(req: ShortlistExportRequest) -> Response:
    if req.format == "json":
        body = json.dumps([it.model_dump() for it in req.items], ensure_ascii=False, indent=2)
        return Response(
            content=body.encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="sourcescout-export.json"'},
        )

    if req.format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "Scene",
            "Platform",
            "Match Type",
            "Score",
            "Title",
            "Author",
            "Duration",
            "Views",
            "URL",
            "Match / Substitute Reason",
            "Query",
        ])
        for it in req.items:
            writer.writerow([
                f"Cảnh {it.scene_index + 1}",
                it.platform.upper(),
                "Trực tiếp" if it.match_type == "direct" else "Thay thế tương đương",
                f"{it.relevance_score}%",
                it.title,
                it.author or "",
                it.duration_text or "",
                it.views_text or "",
                it.url,
                it.match_reason,
                it.matched_query,
            ])
        # UTF-8 with BOM so Excel displays Vietnamese diacritics properly
        return Response(
            content=buf.getvalue().encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="sourcescout-export.csv"'},
        )

    # Markdown export
    lines = [f"# {req.project_title}", "", f"Tổng số source: **{len(req.items)}**", ""]
    for it in req.items:
        badge = "🎯 Trực tiếp" if it.match_type == "direct" else "🔄 Thay thế tương đương"
        lines.append(f"### [{it.platform.upper()}] {it.title}")
        lines.append(f"- **Loại:** {badge} | **Độ liên quan:** {it.relevance_score}% | **Phân cảnh:** Cảnh {it.scene_index + 1}")
        if it.author or it.duration_text or it.views_text:
            meta = " · ".join(x for x in [it.author, it.duration_text, f"{it.views_text} views" if it.views_text else None] if x)
            lines.append(f"- **Thông tin:** {meta}")
        lines.append(f"- **Link gốc:** {it.url}")
        if it.match_reason:
            lines.append(f"- **Gợi ý dựng phim:** {it.match_reason}")
        lines.append("")
    return Response(
        content="\n".join(lines).encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sourcescout-export.md"'},
    )
