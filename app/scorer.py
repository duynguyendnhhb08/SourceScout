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
    "tv_asahi_news", "ybs.news", "newspicks", "afpbb",
)

RAW_SHOCK_SIGNALS = (
    "衝撃", "瞬間", "現場", "迷惑", "炎上", "実態", "悲鳴", "怒り",
    "ブチギレ", "大混乱", "ドラレコ", "防犯カメラ", "逮捕", "激撮",
    "ヤバい", "やばい", "限界", "深刻", "緊急", "裏側", "騒然", "謝罪",
    "被害", "暴走", "襲撃", "強盗", "崩壊", "異物混入", "高騰", "米騒動",
    "逆走", "危険運転", "トラブル", "喧嘩", "パニック", "倒産", "閉店",
    "孤独死", "ゴミ屋敷", "過労", "ブラック企業", "大荒れ", "抗議", "デモ",
    "棚が空", "乗れない", "黒い幕", "立ち入り禁止", "[video]",
    "caught on camera", "chaos", "outrage", "scandal", "crisis", "shocking",
)

TAME_FILLER_SIGNALS = (
    "ambient", "relaxing", "asmr", "sleep", "bgm", "lofi", "lo-fi",
    "virtual walk", "walking tour", "study with me", "travel guide",
    "癒し", "作業用", "睡眠用", "お散歩", "観光案内", "おすすめスポット",
)


def _has_japanese(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", text or ""))


def _is_jp_news_channel(author: str | None, title: str | None) -> bool:
    blob = f"{author or ''} {title or ''}".lower()
    return any(ch in blob for ch in JP_NEWS_CHANNELS)


def _count_shock_signals(text: str) -> int:
    low = (text or "").lower()
    return sum(1 for sig in RAW_SHOCK_SIGNALS if sig in low)


def _is_tame_filler(text: str) -> bool:
    low = (text or "").lower()
    return any(sig in low for sig in TAME_FILLER_SIGNALS)


def _tokenize(text: str) -> set[str]:
    """Extract both Latin/Vietnamese tokens AND Japanese kanji/katakana/hiragana tokens."""
    if not text:
        return set()
    tokens: set[str] = set()

    nfkd = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d")
    tokens.update(re.findall(r"[a-z0-9]{2,}", plain))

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
    raw_shock_mode: bool = True,
) -> list[SourceItem]:
    """Deduplicate by canonical URL and score each source 0-100 prioritizing topic-exact, raw, shocking Japan clips."""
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

        # Direct closeness against BOTH global story backbone AND beat-specific core keywords!
        core_kws = item.core_keywords or []
        global_kws = item.global_keywords or core_kws
        core_hits = 0
        if core_kws:
            for kw in core_kws:
                if kw and (kw.lower() in target_text.lower() or (_tokenize(kw) & target_toks)):
                    core_hits += 1
        global_hits = 0
        main_subject_hit = False
        if global_kws:
            for idx_g, kw in enumerate(global_kws):
                if kw and (kw.lower() in target_text.lower() or (_tokenize(kw) & target_toks)):
                    global_hits += 1
                    if idx_g == 0:
                        main_subject_hit = True

        core_ratio = core_hits / max(len(core_kws), 1) if core_kws else q_overlap
        global_ratio = global_hits / max(len(global_kws), 1) if global_kws else core_ratio

        base = 40 if item.match_type == "direct" else 38
        score = base + int(global_ratio * 24) + int(core_ratio * 22) + int(q_overlap * 18) + int(s_overlap * 6)

        if main_subject_hit:
            score += 10

        # Strictly penalize off-story drift on direct matches
        if item.match_type == "direct" and global_kws and global_hits == 0:
            score -= 24
        elif item.match_type == "direct" and core_kws and core_hits == 0:
            score -= 16
        elif q_overlap == 0 and s_overlap == 0:
            score -= 14

        is_jp_news = _is_jp_news_channel(item.author, item.title)
        item.is_japan_news_channel = is_jp_news

        shock_hits = _count_shock_signals(target_text)
        item.is_raw_shock = shock_hits >= 1

        has_jp_ctx = _has_japanese(target_text) or any(
            k in target_text.lower()
            for k in ("japan", "tokyo", "osaka", "kyoto", "shibuya", "shinjuku", "hokkaido", "yen", "nhật")
        )

        if japan_only:
            if has_jp_ctx:
                score += 7
            else:
                score -= 18

        if prefer_jp_news and is_jp_news:
            score += 8 if item.match_type == "direct" else 5

        if raw_shock_mode:
            if shock_hits >= 2:
                score += 12
            elif shock_hits == 1:
                score += 7
            if _is_tame_filler(target_text):
                score -= 16

        if item.thumbnail:
            score += 3

        if item.views and item.views > 0:
            score += min(8, int(math.log10(item.views + 1) * 1.3))

        # Sweet-spot duration for punchy news clips / eyewitness footage (10s - 12min)
        if item.duration_sec is not None:
            if 10 <= item.duration_sec <= 720:
                score += 4
            elif item.duration_sec > 2400:
                score -= 8

        item.relevance_score = max(12, min(99, score))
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
            -(1 if x.is_raw_shock else 0),
            -(x.views or 0),
        )
    )
    return ranked
