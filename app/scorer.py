from __future__ import annotations

import math
import re
import unicodedata

from .models import SourceItem

JP_NEWS_CHANNELS = (
    "annnews", "tbs news", "fnn", "日テレnews", "テレ東biz", "nhk",
    "abema", "mbs news", "カンテレ", "読売テレビ", "東海テレビ",
    "stvニュース", "htb北海道ニュース", "kbcニュース", "朝日新聞",
    "産経ニュース", "毎日新聞", "時事通信", "共同通信", "kyodo",
    "jiji", "news24", "テレビ東京", "フジテレビ", "テレビ朝日", "nippon tv",
)


def _has_japanese(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", text or ""))


def _is_jp_news_channel(author: str | None, title: str | None) -> bool:
    blob = f"{author or ''} {title or ''}".lower()
    return any(ch in blob for ch in JP_NEWS_CHANNELS)


def _tokenize(text: str) -> set[str]:
    """Extract both Latin/Vietnamese tokens AND Japanese kanji/katakana/hiragana tokens."""
    if not text:
        return set()
    tokens: set[str] = set()

    # Latin / numbers
    nfkd = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d")
    tokens.update(re.findall(r"[a-z0-9]{2,}", plain))

    # Japanese kanji / katakana blocks + 2-char bigrams for strong partial matching
    for chunk in re.findall(r"[\u4e00-\u9faf\u30a0-\u30ff]{2,}", text):
        tokens.add(chunk)
        if len(chunk) > 2:
            for i in range(len(chunk) - 1):
                tokens.add(chunk[i : i + 2])

    return tokens


def format_duration(seconds: int | None) -> str | None:
    if seconds is None or seconds < 0:
        return None
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def format_views(views: int | None) -> str | None:
    if views is None or views < 0:
        return None
    if views >= 1_000_000_000:
        return f"{views / 1_000_000_000:.1f}B"
    if views >= 1_000_000:
        return f"{views / 1_000_000:.1f}M"
    if views >= 1_000:
        return f"{views / 1_000:.1f}K"
    return str(views)


def score_and_deduplicate(
    items: list[SourceItem],
    japan_only: bool = True,
    prefer_jp_news: bool = True,
) -> list[SourceItem]:
    """Deduplicate by canonical URL and score each source 0-100 for Japan-news video editing."""
    by_url: dict[str, SourceItem] = {}

    for item in items:
        key = item.url.split("?")[0].rstrip("/").lower()
        if item.platform == "youtube" and "v=" in item.url:
            m = re.search(r"v=([A-Za-z0-9_-]{11})", item.url)
            if m:
                key = f"yt:{m.group(1).lower()}"

        query_toks = _tokenize(item.matched_query)
        scene_toks = _tokenize(item.scene_text)
        target_text = f"{item.title} {item.snippet or ''} {item.author or ''}"
        target_toks = _tokenize(target_text)

        q_overlap = len(query_toks & target_toks) / max(len(query_toks), 1)
        s_overlap = len(scene_toks & target_toks) / max(len(scene_toks), 1)

        base = 50 if item.match_type == "direct" else 46
        score = base + int(q_overlap * 32) + int(s_overlap * 12)

        # Detect Japanese TV/News channels & authentic Japan context
        is_jp_news = _is_jp_news_channel(item.author, item.title)
        item.is_japan_news_channel = is_jp_news

        has_jp_ctx = _has_japanese(target_text) or any(
            k in target_text.lower()
            for k in ("japan", "tokyo", "osaka", "kyoto", "shibuya", "shinjuku", "hokkaido", "yen", "nhật")
        )

        if japan_only:
            if has_jp_ctx:
                score += 8
            else:
                score -= 16  # Penalize off-region Western/non-Japan footage

        if prefer_jp_news and is_jp_news:
            score += 9 if item.match_type == "direct" else 4

        title_low = (item.title or "").lower()
        if any(k in title_low for k in ("4k", "映像", "街並み", "ニュース", "b-roll", "footage", "フリー素材", "walk", "cinematic")):
            score += 5

        if item.thumbnail:
            score += 3

        if item.views and item.views > 0:
            score += min(7, int(math.log10(item.views + 1) * 1.15))

        # Sweet-spot duration for news footage / B-roll (15s - 15min)
        if item.duration_sec is not None:
            if 15 <= item.duration_sec <= 900:
                score += 4
            elif item.duration_sec > 3600:
                score -= 6

        item.relevance_score = max(15, min(99, score))
        if item.duration_sec is not None and not item.duration_text:
            item.duration_text = format_duration(item.duration_sec)
        if item.views is not None and not item.views_text:
            item.views_text = format_views(item.views)

        existing = by_url.get(key)
        if existing is None:
            by_url[key] = item
        else:
            if (item.match_type == "direct" and existing.match_type == "substitute") or (
                item.relevance_score > existing.relevance_score
            ):
                by_url[key] = item

    ranked = list(by_url.values())
    ranked.sort(
        key=lambda x: (
            0 if x.match_type == "direct" else 1,
            -x.relevance_score,
            -(x.views or 0),
        )
    )
    return ranked
