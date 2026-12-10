from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

PlatformType = Literal["youtube", "tiktok", "x"]
MatchType = Literal["direct", "substitute"]
DepthType = Literal["fast", "standard", "deep"]
LanguageMode = Literal["ja", "ja_en", "ja_vi", "both", "vi", "en"]


class QueryItem(BaseModel):
    query: str
    match_type: MatchType
    reason: str
    language: str = "ja"
    scene_index: int = 0
    scene_text: str = ""
    core_keywords: list[str] = Field(default_factory=list)
    global_keywords: list[str] = Field(default_factory=list)


class ArticleUnderstanding(BaseModel):
    headline_vi: str = ""
    headline_ja: str = ""
    story_summary_vi: str = ""
    global_keywords: list[str] = Field(default_factory=list)
    main_subject: str = ""
    detected_theme: str = ""
    total_chars: int = 0
    total_beats: int = 1


class ScenePlan(BaseModel):
    scene_index: int
    scene_text: str
    visual_theme: str
    translated_ja: str = ""
    extracted_keywords: list[str] = Field(default_factory=list)
    direct_queries: list[QueryItem] = Field(default_factory=list)
    substitute_queries: list[QueryItem] = Field(default_factory=list)


class SourceItem(BaseModel):
    id: str
    platform: PlatformType
    match_type: MatchType
    title: str
    url: str
    thumbnail: Optional[str] = None
    author: Optional[str] = None
    author_url: Optional[str] = None
    duration_sec: Optional[int] = None
    duration_text: Optional[str] = None
    views: Optional[int] = None
    views_text: Optional[str] = None
    published: Optional[str] = None
    snippet: Optional[str] = None
    relevance_score: int = 50
    match_reason: str = ""
    matched_query: str = ""
    core_keywords: list[str] = Field(default_factory=list)
    global_keywords: list[str] = Field(default_factory=list)
    scene_index: int = 0
    scene_text: str = ""
    is_short: bool = False
    embed_url: Optional[str] = None
    source_engine: str = ""
    is_japan_news_channel: bool = False
    is_raw_shock: bool = False


class SearchRequest(BaseModel):
    content: str = Field(..., min_length=2, max_length=20000)
    platforms: list[PlatformType] = Field(default_factory=lambda: ["youtube", "tiktok", "x"])
    include_substitutes: bool = True
    split_scenes: bool = True
    japan_only: bool = True
    prefer_jp_news: bool = True
    raw_shock_mode: bool = True
    depth: DepthType = "standard"
    language_mode: LanguageMode = "ja_en"
    custom_queries: Optional[list[QueryItem]] = None
    custom_scenes: Optional[list[ScenePlan]] = None
    custom_understanding: Optional[ArticleUnderstanding] = None


class SearchResponse(BaseModel):
    session_id: str
    created_at: str
    mode_used: str
    content: str
    understanding: Optional[ArticleUnderstanding] = None
    scenes: list[ScenePlan]
    results: list[SourceItem]
    stats: dict
    warnings: list[str] = Field(default_factory=list)


class AppSettings(BaseModel):
    ai_provider: Literal["none", "gemini", "openai_compat"] = "none"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    serper_api_key: str = ""
    tavily_api_key: str = ""
    youtube_api_key: str = ""
    auto_update: bool = True


class ShortlistExportRequest(BaseModel):
    format: Literal["markdown", "csv", "json"] = "markdown"
    items: list[SourceItem]
    project_title: str = "SourceScout Japan News"
