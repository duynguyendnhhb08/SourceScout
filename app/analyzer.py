from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from typing import Any

import httpx

from .models import AppSettings, LanguageMode, QueryItem, ScenePlan

# Exact domain term dictionary (augments neural translation with Japanese news phrasing)
JP_TERM_MAP: dict[str, str] = {
    "nhật bản": "日本",
    "nhật": "日本",
    "japan": "日本",
    "tokyo": "東京",
    "osaka": "大阪",
    "kyoto": "京都",
    "hokkaido": "北海道",
    "sapporo": "札幌",
    "fukuoka": "福岡",
    "nagoya": "名古屋",
    "yokohama": "横浜",
    "okinawa": "沖縄",
    "nara": "奈良",
    "hiroshima": "広島",
    "sendai": "仙台",
    "kobe": "神戸",
    "shibuya": "渋谷",
    "shinjuku": "新宿",
    "kabukicho": "歌舞伎町",
    "akihabara": "秋葉原",
    "ginza": "銀座",
    "asakusa": "浅草",
    "harajuku": "原宿",
    "ikebukuro": "池袋",
    "gion": "祇園",
    "kiyomizu": "清水寺",
    "kawaguchiko": "河口湖",
    "núi phú sĩ": "富士山",
    "phú sĩ": "富士山",
    "fuji": "富士山",
    "narita": "成田空港",
    "haneda": "羽田空港",
    "shinkansen": "新幹線",
    "konbini": "コンビニ",
    "cửa hàng tiện lợi": "コンビニ",
    "seven eleven": "セブンイレブン",
    "7-eleven": "セブンイレブン",
    "lawson": "ローソン",
    "familymart": "ファミリーマート",
    "uniqlo": "ユニクロ",
    "toyota": "トヨタ",
    "honda": "ホンダ",
    "nissan": "日産",
    "sony": "ソニー",
    "nintendo": "任天堂",
    "softbank": "ソフトバンク",
    "rakuten": "楽天",
    "don quijote": "ドンキホーテ",
    "yoshinoya": "吉野家",
    "sukiya": "すき家",
    "sushiro": "スシロー",
    "kura sushi": "くら寿司",
    "jr": "JR",
    "nhk": "NHK",
    "boj": "日銀",
    "giá gạo": "コメ価格",
    "thiếu gạo": "コメ不足",
    "gạo dự trữ": "備蓄米",
    "siêu thị": "スーパー",
    "hàng giảm giá": "半額シール",
    "tăng giá": "値上げ",
    "vật giá": "物価高",
    "đồng yên": "円安",
    "yên giảm": "円安",
    "yên yếu": "円安",
    "xe buýt": "市バス",
    "quá tải": "大混雑",
    "du khách": "外国人観光客",
    "khách nước ngoài": "外国人観光客",
    "chặn tầm nhìn": "黒い幕",
    "ngộ độc": "食中毒",
    "dị vật": "異物混入",
    "thực tập sinh": "技能実習生",
    "kỹ năng đặc định": "特定技能",
    "tokutei": "特定技能",
    "thiếu nhân lực": "人手不足",
    "thiếu lao động": "人手不足",
    "phá sản": "倒産",
    "đóng cửa": "閉店",
    "sa thải": "リストラ",
    "tăng ca": "残業",
    "công ty đen": "ブラック企業",
    "black company": "ブラック企業",
    "karoshi": "過労死",
    "chết cô độc": "孤独死",
    "hikikomori": "引きこもり",
    "nhà bỏ hoang": "空き家",
    "akiya": "空き家",
    "già hóa": "高齢化",
    "tỷ lệ sinh": "少子化",
    "bắt giữ": "逮捕",
    "trộm cắp": "窃盗",
    "lừa đảo": "詐欺",
    "tai nạn": "事故",
    "đi ngược chiều": "逆走",
    "xe đạp": "自転車",
    "nghe điện thoại": "ながらスマホ",
    "phạt tiền": "反則金",
    "tàu điện": "満員電車",
    "động đất": "地震",
    "sóng thần": "津波",
    "bão": "台風",
    "lũ lụt": "冠水",
    "sạt lở": "土砂崩れ",
    "cháy": "火災",
    "nắng nóng": "猛暑",
    "gấu": "クマ",
    "bắt nạt": "いじめ",
    "bê bối": "不祥事",
    "xin lỗi": "謝罪会見",
    "biểu tình": "デモ",
}

JP_STOP_TOKENS = {
    "日本", "全国", "現在", "最近", "今年", "昨年", "今日", "昨日", "今回",
    "今後", "結果", "状況", "影響", "理由", "方法", "場合", "多く", "多数",
    "一部", "全体", "人々", "人間", "自分", "相手", "場所", "時間", "毎日",
    "連続", "発生", "確認", "発表", "報道", "判明", "開始", "実施", "対応",
    "対策", "問題", "状態", "原因", "以上", "以下", "程度", "非常", "大変",
    "深刻", "急増", "増加", "減少", "特に", "一方", "ため", "こと", "もの",
    "など", "よう", "それ", "これ", "あれ", "ここ", "そこ", "チェーン",
    "日本最大", "最大", "余儀", "一連", "決定", "発見", "世論", "衝撃",
    "ソーシャルネットワーク", "公的", "店舗", "県内", "各地", "周辺",
    "強制", "必要", "可能", "注目", "話題", "指摘", "説明", "主張", "予定",
}

# Raw, dramatic contextual substitute B-roll bank (always anchored to the same topic/industry)
JP_CONCEPT_BANK: list[dict[str, Any]] = [
    {
        "triggers": ["gạo", "giá gạo", "thiếu gạo", "vật giá", "tăng giá", "lạm phát", "siêu thị", "đắt đỏ", "chi tiêu", "yên", "円安", "物価高", "値上げ", "コメ", "米騒動"],
        "theme": "Bão giá, Thiếu gạo & Cơn sốc vật giá Nhật",
        "substitutes": [
            ("スーパー 値上げ 棚が空 客の悲鳴 ニュース", "Cảnh thật kệ hàng siêu thị Nhật trống trơn / bảng giá tăng sốc kèm phản ứng bức xúc"),
            ("半額シール 争奪戦 スーパー 節約 生活苦 ニュース", "Cảnh thực tế người Nhật săn hàng giảm giá buổi tối để minh họa áp lực chi tiêu"),
            ("円安 急落 為替 衝撃 ニュース 日本経済", "Cảnh bảng tỷ giá đồng Yên lao dốc trên bản tin kinh tế Nhật"),
        ],
    },
    {
        "triggers": ["du lịch", "du khách", "quá tải", "khách nước ngoài", "inbound", "overtourism", "kyoto", "phú sĩ", "gion", "chặn", "hàng rào", "インバウンド", "オーバーツーリズム", "観光客", "迷惑"],
        "theme": "Quá tải du lịch & Khách gây rối tại Nhật",
        "substitutes": [
            ("京都 市バス 乗れない 大混雑 住民の怒り ニュース", "Cảnh thật người dân Kyoto không chen nổi lên xe buýt, bức xúc trước dòng du khách quá tải"),
            ("富士山 撮影スポット 危険横断 迷惑 外国人 激撮", "Cảnh thật du khách băng qua đường nguy hiểm/trèo rào chụp ảnh núi Phú Sĩ"),
            ("外国人観光客 トラブル マナー違反 現場 ニュース", "Clip thật xung đột/nhắc nhở du khách thiếu ý thức ngoài hiện trường tại Nhật"),
        ],
    },
    {
        "triggers": ["cảnh sát", "bắt giữ", "tội phạm", "trộm", "cướp", "lừa đảo", "vụ án", "bạo lực", "đâm", "án mạng", "dao", "phá hoại", "tấn công", "逮捕", "事件", "警察", "強盗", "詐欺", "防犯カメラ"],
        "theme": "Tội phạm, Bắt giữ & Camera hiện trường Nhật",
        "substitutes": [
            ("防犯カメラ 捉えた 犯行 瞬間 衝撃 ニュース 日本", "Cảnh trích xuất CCTV thật ghi lại khoảnh khắc phạm tội tại Nhật"),
            ("警察 パトカー 急行 現場 規制線 緊迫 ニュース", "Cảnh hiện trường giăng dây phong tỏa (規制線) và xe cảnh sát Nhật hú còi khẩn cấp"),
            ("現行犯逮捕 騒然 現場 ニュース 日本", "Cảnh hiện trường hỗn loạn lực lượng cảnh sát Nhật khống chế đối tượng"),
        ],
    },
    {
        "triggers": ["tai nạn", "giao thông", "đâm xe", "xe đạp", "tàu điện", "shinkansen", "đi ngược chiều", "tài xế", "nghe điện thoại", "phạt tiền", "交通", "事故", "ドラレコ", "逆走", "自転車", "ながらスマホ"],
        "theme": "Tai nạn, Camera hành trình & Siết luật giao thông Nhật",
        "substitutes": [
            ("ドラレコ 衝撃 瞬間 危険運転 事故 日本", "Clip camera hành trình (Dashcam) thật tại Nhật ghi lại khoảnh khắc va chạm/vi phạm"),
            ("自転車 違反 警察 取り締まり 現場 ニュース", "Cảnh cảnh sát Nhật dừng xe bắt phạt trực tiếp người vi phạm ngoài đường phố"),
            ("満員電車 遅延 大混乱 現場 東京", "Cảnh nhà ga Tokyo hỗn loạn vì sự cố tàu điện"),
        ],
    },
    {
        "triggers": ["động đất", "sóng thần", "bão", "lũ lụt", "sạt lở", "cháy", "thiên tai", "nắng nóng", "tuyết", "地震", "津波", "台風", "火災", "土砂崩れ", "冠水", "猛暑"],
        "theme": "Thiên tai, Cháy nổ & Khoảnh khắc kinh hoàng Nhật",
        "substitutes": [
            ("地震 瞬間 激しい揺れ ドラレコ 防犯カメラ 日本", "Clip thật khoảnh khắc rung lắc dữ dội từ camera tại Nhật"),
            ("大雨 冠水 道路 川のように 現場 映像 日本", "Cảnh đường phố Nhật ngập sâu/nước chảy xiết quay trực tiếp tại hiện trường"),
            ("火災 現場 黒煙 炎上 消防車 騒然 日本", "Cảnh hiện trường hỏa hoạn bốc khói đen và xe cứu hỏa Nhật khẩn cấp"),
        ],
    },
    {
        "triggers": ["lao động", "thiếu nhân lực", "thực tập sinh", "tokutei", "lương", "tăng ca", "công ty đen", "sa thải", "phá sản", "đóng cửa", "nợ lương", "人手不足", "残業", "ブラック企業", "倒産", "過労"],
        "theme": "Khủng hoảng Lao động, Công ty đen & Phá sản Nhật",
        "substitutes": [
            ("人手不足 閉店 廃業 悲鳴 現場 ニュース 日本", "Phóng sự thực tế chủ doanh nghiệp Nhật phải đóng cửa vì kiệt quệ nhân lực"),
            ("東京 終電 疲れ果てた サラリーマン 現実 ニュース", "Cảnh thật nhân viên Nhật kiệt sức giờ tan ca muộn ở Tokyo"),
            ("技能実習生 外国人労働者 現場 実態 ニュース", "Phóng sự hiện trường về thực tập sinh / lao động nước ngoài tại Nhật"),
        ],
    },
    {
        "triggers": ["dân số", "già hóa", "người già", "tỷ lệ sinh", "cô đơn", "chết cô độc", "nhà bỏ hoang", "akiya", "hikikomori", "少子化", "高齢化", "孤独死", "空き家", "引きこもり"],
        "theme": "Khủng hoảng Dân số, Chết cô độc & Nhà bỏ hoang Nhật",
        "substitutes": [
            ("崩壊寸前 放置 空き家 近隣住民 怒り ニュース 日本", "Cảnh thật nhà bỏ hoang đổ nát gây bức xúc khu dân cư Nhật"),
            ("孤独死 特殊清掃 現場 実態 ドキュメンタリー 日本", "Phóng sự thật về hiện trường chết cô độc tại Nhật"),
        ],
    },
    {
        "triggers": ["ẩm thực", "nhà hàng", "quán ăn", "cơm bò", "súp miso", "sukiya", "sushiro", "konbini", "bẩn", "ngộ độc", "dị vật", "chuột", "liếm", "sushi", "ramen", "bê bối", "xin lỗi", "食中毒", "異物混入", "迷惑動画", "炎上", "謝罪", "すき家", "ネズミ", "味噌汁"],
        "theme": "Bê bối Vệ sinh thực phẩm, Dị vật & Xin lỗi tại Nhật",
        "substitutes": [
            ("飲食店 異物混入 衛生問題 謝罪 ニュース 日本", "Bản tin các vụ dị vật/mất vệ sinh tại chuỗi nhà hàng Nhật kèm phản ứng khách hàng"),
            ("企業 謝罪会見 頭を下げる フラッシュ ニュース 日本", "Cảnh lãnh đạo doanh nghiệp Nhật cúi đầu họp báo xin lỗi trước báo giới"),
            ("食中毒 営業停止 保健所 立ち入り ニュース 日本", "Cảnh quán ăn Nhật bị đình chỉ hoạt động/thanh tra y tế kiểm tra"),
        ],
    },
    {
        "triggers": ["gấu", "hươu", "động vật", "クマ", "熊", "襲撃", "出没", "鹿"],
        "theme": "Gấu tấn công khu dân cư & Sự cố động vật Nhật",
        "substitutes": [
            ("クマ 市街地 突進 ドラレコ 防犯カメラ 衝撃 日本", "Clip camera hành trình/CCTV thật ghi lại cảnh gấu xuất hiện ở khu dân cư Nhật"),
            ("奈良の鹿 迷惑行為 炎上 現場 ニュース", "Clip hiện trường vụ việc liên quan hươu Nara tại Nhật"),
        ],
    },
    {
        "triggers": ["học sinh", "trường học", "bắt nạt", "giáo viên", "いじめ", "学校", "教師", "不祥事"],
        "theme": "Bắt nạt học đường & Bê bối giáo dục Nhật",
        "substitutes": [
            ("教育委員会 謝罪会見 いじめ 重大事態 ニュース 日本", "Cảnh Hội đồng Giáo dục/nhà trường Nhật họp báo xin lỗi về bê bối học đường"),
        ],
    },
    {
        "triggers": ["chính trị", "thủ tướng", "thuế", "biểu tình", "bầu cử", "quốc hội", "政治", "増税", "デモ", "国会", "裏金"],
        "theme": "Tranh cãi Chính trị, Tăng thuế & Biểu tình Nhật",
        "substitutes": [
            ("国会 大荒れ 怒号 追及 ニュース 映像 日本", "Cảnh nghị trường Quốc hội Nhật tranh cãi nảy lửa"),
            ("財務省 首相官邸前 抗議 デモ 増税 反対 現場", "Cảnh người dân Nhật biểu tình phản đối tăng thuế trước Bộ Tài chính / Phủ Thủ tướng"),
        ],
    },
]


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d").replace("Đ", "D")


def _has_japanese(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", text or ""))


def split_into_scenes(content: str, split_scenes: bool = True, max_scenes: int = 5) -> list[str]:
    text = content.strip()
    if not text:
        return []
    if not split_scenes or len(text) < 95:
        return [re.sub(r"\s+", " ", text)]

    raw_chunks = re.split(
        r"\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)]|đoạn\s*\d+|cảnh\s*\d+|scene\s*\d+))",
        text,
        flags=re.IGNORECASE,
    )
    chunks = [
        re.sub(r"^\s*(?:[-*•]|\d+[.)]|(?:đoạn|cảnh|scene)\s*\d+[:.\-]?)\s*", "", c, flags=re.IGNORECASE).strip()
        for c in raw_chunks
    ]
    chunks = [re.sub(r"\s+", " ", c) for c in chunks if len(c.strip()) >= 8]

    if len(chunks) <= 1 and len(text) > 170:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", text) if len(s.strip()) >= 10]
        if len(sentences) > 1:
            chunks = []
            buf = ""
            for s in sentences:
                if buf and len(buf) + len(s) > 165:
                    chunks.append(buf.strip())
                    buf = s
                else:
                    buf = (buf + " " + s).strip()
            if buf:
                chunks.append(buf.strip())

    if not chunks:
        return [re.sub(r"\s+", " ", text)]

    if len(chunks) > max_scenes:
        merged = chunks[: max_scenes - 1]
        merged.append(" ".join(chunks[max_scenes - 1 :]))
        return merged
    return chunks


async def _translate_to_japanese(text: str) -> str:
    """Fast, zero-key neural translation of Vietnamese/English news into natural Japanese."""
    if not text.strip() or _has_japanese(text):
        return text.strip()
    try:
        async with httpx.AsyncClient(timeout=6.5) as client:
            resp = await client.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": "auto", "tl": "ja", "dt": "t", "q": text[:700]},
            )
            if resp.status_code == 200:
                data = resp.json()
                translated = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
                if translated.strip():
                    return translated.strip()
    except Exception:
        pass
    return ""


def _extract_jp_terms_from_source(scene_text: str) -> list[str]:
    low = scene_text.lower()
    asc = _strip_accents(low)
    matches: list[tuple[int, int, str]] = []

    for key in sorted(JP_TERM_MAP.keys(), key=len, reverse=True):
        val = JP_TERM_MAP[key]
        k_asc = _strip_accents(key)
        pos = -1
        if len(key) <= 3 and key.isascii():
            m = re.search(rf"\b{re.escape(key)}\b", low)
            if m:
                pos = m.start()
        else:
            pos = low.find(key)
            if pos == -1:
                pos = asc.find(k_asc)
        if pos != -1:
            matches.append((pos, -len(key), val))

    matches.sort(key=lambda x: (x[0], x[1]))
    found: list[str] = []
    seen: set[str] = set()
    for _, _, val in matches:
        if val != "日本" and val not in seen:
            seen.add(val)
            found.append(val)
    return found[:6]


def _extract_keywords_from_ja(ja_text: str, dict_terms: list[str]) -> list[str]:
    """Read translated Japanese news text and extract the sharpest concrete topic keywords in order."""
    if not ja_text:
        return dict_terms[:6]

    candidates: list[tuple[int, int, str]] = []  # (priority_tier, pos, token)

    # Tier 0: Exact quoted names/terms in 「...」 or 『...』 (e.g. 「すき家」, 「青切符」)
    for m in re.finditer(r"[「『]([^」』]{2,18})[」』]", ja_text):
        tok = m.group(1).strip()
        if tok and tok not in JP_STOP_TOKENS:
            candidates.append((0, m.start(), tok))

    # Tier 1: High-value dictionary matches that also appear in or match the article
    for idx, dt in enumerate(dict_terms):
        pos = ja_text.find(dt)
        candidates.append((1, pos if pos >= 0 else 500 + idx, dt))

    # Tier 2: Concrete Kanji compounds, Katakana terms, mixed brand+kanji, and numbers+units
    pattern = r"(?:[0-9０-９,]+(?:円|万円|億円|kg|キロ|人|割|%|％)|[\u30a0-\u30ffー]{2,}|[\u4e00-\u9faf]{2,}|[A-Za-z]{2,}[0-9]*)"
    for m in re.finditer(pattern, ja_text):
        tok = m.group(0).strip()
        if len(tok) < 2 or tok in JP_STOP_TOKENS:
            continue
        # Trim trailing generic suffix like 的 / 化 if overly long
        if len(tok) > 10:
            continue
        candidates.append((2, m.start(), tok))

    # Order primarily by position in sentence (preserving headline subject first), breaking ties by tier
    candidates.sort(key=lambda x: (x[0] if x[0] == 0 else 1, x[1], x[0]))

    final: list[str] = []
    for _, _, tok in candidates:
        # Skip duplicates or substrings already covered by a more specific kept term
        if any(tok == ex or (len(tok) >= 2 and tok in ex) for ex in final):
            continue
        # If new token cleanly supersedes a shorter already-added substring, keep both only if distinct
        final.append(tok)
        if len(final) >= 7:
            break
    return final


def _dedupe_words(text: str, max_words: int = 6) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for w in text.split():
        wl = w.lower()
        if wl not in seen:
            seen.add(wl)
            out.append(w)
        if len(out) >= max_words:
            break
    return " ".join(out)


async def _smart_read_and_plan_scene(
    scene_index: int,
    scene_text: str,
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool,
    prefer_jp_news: bool,
    raw_shock_mode: bool,
) -> ScenePlan:
    # STEP 1: Read content & translate into natural Japanese so we capture EVERY exact noun/event
    translated_ja = await _translate_to_japanese(scene_text)
    dict_terms = _extract_jp_terms_from_source(scene_text)
    extracted_kw = _extract_keywords_from_ja(translated_ja, dict_terms)

    # Match domain concepts (for contextual substitutes & theme label)
    lower_text = f"{scene_text} {translated_ja}".lower()
    ascii_text = _strip_accents(lower_text)
    matched_concepts: list[tuple[int, dict[str, Any]]] = []
    for concept in JP_CONCEPT_BANK:
        hits = 0
        for trig in concept["triggers"]:
            t_low = trig.lower()
            t_asc = _strip_accents(t_low)
            if len(t_low) <= 2 and t_low.isascii():
                if re.search(rf"\b{re.escape(t_low)}\b", lower_text):
                    hits += 2
            else:
                if t_low in lower_text or (t_asc.isascii() and t_asc in ascii_text):
                    hits += 3 if len(t_low) >= 4 else 2
        if hits > 0:
            matched_concepts.append((hits, concept))
    matched_concepts.sort(key=lambda x: x[0], reverse=True)

    direct_queries: list[QueryItem] = []
    substitute_queries: list[QueryItem] = []
    seen_q: set[str] = set()

    def add_q(target: list[QueryItem], q: str, mtype: str, reason: str, lang: str) -> None:
        qn = _dedupe_words(re.sub(r"\s+", " ", q).strip(), max_words=6)
        if len(qn) < 2 or qn.lower() in seen_q:
            return
        seen_q.add(qn.lower())
        target.append(
            QueryItem(
                query=qn,
                match_type=mtype,  # type: ignore[arg-type]
                reason=reason,
                language=lang,
                scene_index=scene_index,
                scene_text=scene_text,
                core_keywords=extracted_kw[:6],
            )
        )

    # STEP 2: Generate LASER-CLOSE Direct Queries built strictly from the extracted keywords of THIS content!
    if extracted_kw:
        top4 = " ".join(extracted_kw[:4])
        top3 = " ".join(extracted_kw[:3])
        top2 = " ".join(extracted_kw[:2])

        # Query 1: Ultra-close exact event keywords + news
        q1_suffix = "ニュース" if prefer_jp_news else ""
        add_q(
            direct_queries,
            f"{top4} {q1_suffix}".strip(),
            "direct",
            f"Bám sát nguyên văn từ khóa cốt lõi rút ra từ nội dung: {' · '.join(extracted_kw[:4])}",
            "ja",
        )

        # Query 2: Raw/Shock eyewitness angle on the EXACT same top 3 keywords
        if raw_shock_mode:
            add_q(
                direct_queries,
                f"{top3} 衝撃 現場 ニュース",
                "direct",
                f"Tìm clip hiện trường thật / khoảnh khắc gây sốc cho đúng vụ việc: {top3}",
                "ja",
            )
        else:
            add_q(
                direct_queries,
                f"{top3} 映像 ニュース",
                "direct",
                f"Tìm clip thời sự gốc Nhật bám sát chủ đề: {top3}",
                "ja",
            )

        # Query 3: Tighter 2-3 keyword query (critical for X Realtime & TikTok where 5-word queries can be too narrow!)
        if len(extracted_kw) >= 2:
            tail = extracted_kw[3] if len(extracted_kw) >= 4 else ("炎上" if raw_shock_mode else "実態")
            add_q(
                direct_queries,
                f"{top2} {tail}",
                "direct",
                f"Truy vấn gọn ({top2} {tail}) để kéo tối đa clip thật & phản ứng dân mạng trên TikTok và X",
                "ja",
            )
    else:
        add_q(
            direct_queries,
            f"日本 {scene_text[:45]} ニュース",
            "direct",
            "Truy vấn trực tiếp từ nội dung bạn nhập",
            "ja",
        )

    # STEP 3: Generate CLOSE Contextual Substitute Queries (anchored to the article's core subject!)
    if include_substitutes:
        anchor = " ".join(extracted_kw[:2]) if extracted_kw else "日本"
        # First substitute: directly anchored to the article's own subject + eyewitness/reaction angle!
        if extracted_kw:
            add_q(
                substitute_queries,
                f"{anchor} 実態 現場 怒り ニュース" if raw_shock_mode else f"{anchor} 街の声 ニュース",
                "substitute",
                f"Cảnh thật / phản ứng bức xúc của người dân liên quan trực tiếp đến '{anchor}' để cắt xen sát mạch tin",
                "ja",
            )

        # Next substitutes: domain-matched raw/dramatic Japanese footage
        for _, concept in matched_concepts[:2]:
            for sub_q, sub_reason in concept["substitutes"][:2]:
                add_q(substitute_queries, sub_q, "substitute", sub_reason, "ja")

        if len(substitute_queries) < 2:
            add_q(
                substitute_queries,
                f"{anchor} 騒然 ニュース 映像",
                "substitute",
                f"Cảnh hiện trường thực tế tại Nhật gần với bối cảnh '{anchor}'",
                "ja",
            )

    if extracted_kw:
        kw_preview = " · ".join(extracted_kw[:4])
        theme_prefix = matched_concepts[0][1]["theme"] if matched_concepts else "Chủ đề tin Nhật"
        visual_theme = f"{theme_prefix} ({kw_preview})"
    else:
        visual_theme = matched_concepts[0][1]["theme"] if matched_concepts else f"Đoạn tin {scene_index + 1}"

    return ScenePlan(
        scene_index=scene_index,
        scene_text=scene_text,
        visual_theme=visual_theme,
        translated_ja=translated_ja,
        extracted_keywords=extracted_kw,
        direct_queries=direct_queries[:3],
        substitute_queries=substitute_queries[:3] if include_substitutes else [],
    )


def _build_ai_prompt(
    scenes: list[str],
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool,
    prefer_jp_news: bool,
    raw_shock_mode: bool,
) -> str:
    shock_instr = (
        "Prioritize RAW, SHOCKING, REAL eyewitness/CCTV/dashcam/news footage (衝撃, 現場, 瞬間, 防犯カメラ, ドラレコ, 怒り, 炎上, 実態, 謝罪会見). "
        "NEVER suggest boring 4K walking tours, scenic drones, or generic stock clips."
        if raw_shock_mode
        else "Keep queries faithful to authentic Japanese TV news and real Japanese footage."
    )

    scenes_payload = [{"scene_index": i, "scene_text": s} for i, s in enumerate(scenes)]
    return f"""You are a senior Japanese news editor & footage researcher (YouTube, TikTok, X).
STEP 1: Read each news paragraph deeply and translate its core meaning into crisp Japanese ('translated_ja').
STEP 2: Extract 4-6 EXACT concrete Japanese keywords ('extracted_keywords': exact brand names, places, objects, actions, numbers, incident terms from the text).
STEP 3: Build search queries STRICTLY anchored to those exact extracted keywords so returned sources are laser-close to the user's news article!

Rules:
- {"PURE JAPAN ONLY: all footage must be from Japan (日本語)." if japan_only else ""}
- {shock_instr}
- Direct queries MUST contain the exact specific keywords from 'extracted_keywords' (3-5 words max, no quotes/operators).
- {"Substitute queries (2-3) MUST be close-context Japanese raw footage/reactions directly usable as cutaways for this exact paragraph, with Vietnamese 'reason'." if include_substitutes else "Return [] for substitute_queries."}
- Return ONLY valid JSON:
{{
  "scenes": [
    {{
      "scene_index": 0,
      "visual_theme": "string in Vietnamese",
      "translated_ja": "concise Japanese news summary of this beat",
      "extracted_keywords": ["keyword1", "keyword2", "keyword3", "keyword4"],
      "direct_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja"}}
      ],
      "substitute_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja"}}
      ]
    }}
  ]
}}

News beats:
{json.dumps(scenes_payload, ensure_ascii=False)}
"""


def _extract_json_block(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


async def _call_gemini(prompt: str, settings: AppSettings) -> dict[str, Any]:
    model = settings.gemini_model.strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, params={"key": settings.gemini_api_key.strip()}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return _extract_json_block(data["candidates"][0]["content"]["parts"][0]["text"])


async def _call_openai_compat(prompt: str, settings: AppSettings) -> dict[str, Any]:
    base = (settings.openai_base_url or "https://api.openai.com/v1").rstrip("/")
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.openai_api_key.strip():
        headers["Authorization"] = f"Bearer {settings.openai_api_key.strip()}"
    payload = {
        "model": settings.openai_model.strip() or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": "You return strictly valid JSON."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
    }
    async with httpx.AsyncClient(timeout=35.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return _extract_json_block(data["choices"][0]["message"]["content"])


async def analyze_content(
    content: str,
    settings: AppSettings,
    include_substitutes: bool = True,
    split_scenes: bool = True,
    language_mode: LanguageMode = "ja_en",
    japan_only: bool = True,
    prefer_jp_news: bool = True,
    raw_shock_mode: bool = True,
) -> tuple[list[ScenePlan], str, list[str]]:
    """Step 1: Read content, extract core Japanese keywords, and generate topic-tight search queries."""
    scenes_text = split_into_scenes(content, split_scenes=split_scenes, max_scenes=5)
    warnings: list[str] = []

    use_ai = (
        (settings.ai_provider == "gemini" and bool(settings.gemini_api_key.strip()))
        or (
            settings.ai_provider == "openai_compat"
            and (
                bool(settings.openai_api_key.strip())
                or "localhost" in settings.openai_base_url
                or "127.0.0.1" in settings.openai_base_url
            )
        )
    )

    if use_ai:
        prompt = _build_ai_prompt(
            scenes_text, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
        )
        try:
            if settings.ai_provider == "gemini":
                parsed = await _call_gemini(prompt, settings)
                mode_label = f"AI Đọc & Trích Từ Khóa ({settings.gemini_model or 'gemini-2.5-flash'})"
            else:
                parsed = await _call_openai_compat(prompt, settings)
                mode_label = f"AI Đọc & Trích Từ Khóa ({settings.openai_model or 'openai-compat'})"

            ai_scenes = parsed.get("scenes", [])
            plans: list[ScenePlan] = []
            for idx, stext in enumerate(scenes_text):
                matched = next((s for s in ai_scenes if s.get("scene_index") == idx), None)
                if not matched and idx < len(ai_scenes):
                    matched = ai_scenes[idx]
                if not matched:
                    plans.append(
                        await _smart_read_and_plan_scene(
                            idx, stext, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
                        )
                    )
                    continue

                ex_kws = [str(k).strip() for k in matched.get("extracted_keywords", []) if str(k).strip()][:7]
                d_qs = [
                    QueryItem(
                        query=str(q.get("query", "")).strip(),
                        match_type="direct",
                        reason=str(q.get("reason", "Khớp trực tiếp từ khóa cốt lõi của bài tin")),
                        language=str(q.get("language", "ja")),
                        scene_index=idx,
                        scene_text=stext,
                        core_keywords=ex_kws,
                    )
                    for q in matched.get("direct_queries", [])
                    if str(q.get("query", "")).strip()
                ][:3]
                s_qs = (
                    [
                        QueryItem(
                            query=str(q.get("query", "")).strip(),
                            match_type="substitute",
                            reason=str(q.get("reason", "Source thay thế cận bối cảnh")),
                            language=str(q.get("language", "ja")),
                            scene_index=idx,
                            scene_text=stext,
                            core_keywords=ex_kws,
                        )
                        for q in matched.get("substitute_queries", [])
                        if str(q.get("query", "")).strip()
                    ][:3]
                    if include_substitutes
                    else []
                )
                plans.append(
                    ScenePlan(
                        scene_index=idx,
                        scene_text=stext,
                        visual_theme=str(matched.get("visual_theme", f"Đoạn tin {idx + 1}")),
                        translated_ja=str(matched.get("translated_ja", "")),
                        extracted_keywords=ex_kws,
                        direct_queries=d_qs,
                        substitute_queries=s_qs,
                    )
                )
            if plans:
                return plans, mode_label, warnings
        except Exception as exc:
            warnings.append(f"AI fallback sang Smart Reader ({type(exc).__name__})")

    plans = list(
        await asyncio.gather(
            *(
                _smart_read_and_plan_scene(
                    i, s, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
                )
                for i, s in enumerate(scenes_text)
            )
        )
    )
    return plans, "Smart Reader · Tự đọc & trích từ khóa Nhật (Free)", warnings
