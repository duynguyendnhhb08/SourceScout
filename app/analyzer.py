from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from collections import Counter
from typing import Any

import httpx

from .models import AppSettings, ArticleUnderstanding, LanguageMode, QueryItem, ScenePlan

# Exact domain term dictionary (augments neural translation with sharp Japanese news phrasing)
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
    "tottori": "鳥取",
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
    "đóng cửa": "一時閉店",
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
    "xin lỗi": "謝罪",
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
    "写真", "画像", "動画", "投稿", "批判", "会社", "企業", "男性", "女性",
    "人物", "事件", "現場", "ニュース", "情報", "内容", "事実", "調査",
    "支店", "支社", "本社", "レストランチェーン", "チェーン店", "メディア",
    "危機", "直面", "急速", "注文", "朝食", "昼食", "夕食", "通知", "声明",
    "規定", "手順", "圧力", "宣言", "公表", "徹底", "顧客", "市民", "国民",
    "利用", "営業", "運営", "組織", "社会", "国内", "地域", "地方", "当局",
    "報道", "記事", "拡散", "議論", "反発", "要求", "継続", "拡大", "縮小",
    "重大", "迅速", "完全", "見直し", "プロセス", "チェック", "実施", "撮影",
}

JP_CONCEPT_BANK: list[dict[str, Any]] = [
    {
        "triggers": ["gạo", "giá gạo", "thiếu gạo", "vật giá", "tăng giá", "lạm phát", "siêu thị", "đắt đỏ", "chi tiêu", "yên", "円安", "物価高", "値上げ", "コメ", "米騒動"],
        "theme": "Bão giá, Thiếu gạo & Cơn sốc vật giá Nhật",
        "substitutes": [
            ("スーパー 値上げ 棚が空 客の悲鳴 ニュース", "Cảnh thật kệ siêu thị Nhật trống trơn / bảng giá tăng sốc kèm phản ứng bức xúc"),
            ("半額シール 争奪戦 スーパー 節約 生活苦 ニュース", "Cảnh thực tế người Nhật săn hàng giảm giá buổi tối minh họa áp lực chi tiêu"),
            ("円安 急落 為替 衝撃 ニュース 日本経済", "Cảnh bảng tỷ giá đồng Yên lao dốc trên bản tin kinh tế Nhật"),
        ],
    },
    {
        "triggers": ["du lịch", "du khách", "quá tải", "khách nước ngoài", "inbound", "overtourism", "kyoto", "phú sĩ", "gion", "chặn", "hàng rào", "インバウンド", "オーバーツーリズム", "観光客", "迷惑"],
        "theme": "Quá tải du lịch & Khách gây rối tại Nhật",
        "substitutes": [
            ("京都 市バス 乗れない 大混雑 住民の怒り ニュース", "Cảnh thật người dân Kyoto không chen nổi lên xe buýt, bức xúc trước dòng du khách"),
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


def split_full_article_into_beats(content: str, split_scenes: bool = True, max_beats: int = 6) -> list[str]:
    """Read a FULL news article (even 10+ paragraphs) and segment into coherent narrative beats without truncating."""
    text = content.strip()
    if not text:
        return []
    if not split_scenes or len(text) < 110:
        return [re.sub(r"\s+", " ", text)]

    raw_paras = re.split(
        r"\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)]|đoạn\s*\d+|cảnh\s*\d+|scene\s*\d+))",
        text,
        flags=re.IGNORECASE,
    )
    paras = [
        re.sub(r"^\s*(?:[-*•]|\d+[.)]|(?:đoạn|cảnh|scene)\s*\d+[:.\-]?)\s*", "", c, flags=re.IGNORECASE).strip()
        for c in raw_paras
    ]
    paras = [re.sub(r"\s+", " ", c) for c in paras if len(c.strip()) >= 10]

    # Single-newline multi-paragraph paste
    if len(paras) <= 1 and "\n" in text:
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines() if len(ln.strip()) >= 15]
        if len(lines) > 1:
            paras = lines

    # Long single block -> group sentences cleanly
    if len(paras) <= 1 and len(text) > 220:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", text) if len(s.strip()) >= 10]
        if len(sentences) > 1:
            paras = []
            buf = ""
            for s in sentences:
                if buf and len(buf) + len(s) > 240:
                    paras.append(buf.strip())
                    buf = s
                else:
                    buf = (buf + " " + s).strip()
            if buf:
                paras.append(buf.strip())

    if not paras:
        return [re.sub(r"\s+", " ", text)]

    # If article has more than max_beats paragraphs, evenly group adjacent paragraphs into coherent beats
    if len(paras) > max_beats:
        grouped: list[str] = []
        n = len(paras)
        for i in range(max_beats):
            start = (i * n) // max_beats
            end = ((i + 1) * n) // max_beats
            chunk = " ".join(paras[start:end]).strip()
            if chunk:
                grouped.append(chunk)
        return grouped
    return paras


async def _translate_chunk_ja(client: httpx.AsyncClient, text: str) -> str:
    if not text.strip() or _has_japanese(text):
        return text.strip()
    try:
        resp = await client.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "ja", "dt": "t", "q": text[:1600]},
        )
        if resp.status_code == 200:
            data = resp.json()
            translated = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
            if translated.strip():
                return translated.strip()
    except Exception:
        pass
    return ""


async def _translate_all_beats_ja(beats: list[str]) -> list[str]:
    """Translate ALL beats of the full article concurrently without losing any text."""
    async with httpx.AsyncClient(timeout=9.0) as client:
        return list(await asyncio.gather(*(_translate_chunk_ja(client, b) for b in beats)))


def _extract_dict_terms(text: str) -> list[str]:
    """Match Vietnamese/English terms with strict word boundaries & diacritic accuracy (no 'tẩy chay' -> 'cháy'!)."""
    low = text.lower()
    matches: list[tuple[int, int, str]] = []
    for key in sorted(JP_TERM_MAP.keys(), key=len, reverse=True):
        val = JP_TERM_MAP[key]
        # Strict word-boundary match preserving Vietnamese diacritics!
        m = re.search(rf"(?<![\wÀ-ỹ]){re.escape(key)}(?![\wÀ-ỹ])", low)
        if m:
            matches.append((m.start(), -len(key), val))
    matches.sort(key=lambda x: (x[0], x[1]))
    out: list[str] = []
    seen: set[str] = set()
    for _, _, val in matches:
        if val != "日本" and val not in seen:
            seen.add(val)
            out.append(val)
    return out


def _extract_ja_tokens(ja_text: str) -> list[tuple[int, int, str]]:
    """Return list of (priority_tier, pos, token) from Japanese text."""
    if not ja_text:
        return []
    out: list[tuple[int, int, str]] = []

    # Tier 0: Quoted proper names / brands / key concepts in 「...」 or 『...』
    for m in re.finditer(r"[「『]([^」』]{2,16})[」』]", ja_text):
        tok = m.group(1).strip()
        if tok and tok not in JP_STOP_TOKENS:
            out.append((0, m.start(), tok))

    # Tier 1: Concrete Katakana words, Kanji compounds, numbers+units, Latin acronyms
    pattern = r"(?:[0-9０-９,]+(?:円|万円|億円|店舗|軒|kg|キロ|人|割|%|％)|[\u30a0-\u30ffー]{2,}|[\u4e00-\u9faf]{2,}|[A-Za-z]{2,}[0-9]*)"
    for m in re.finditer(pattern, ja_text):
        tok = m.group(0).strip()
        if len(tok) < 2 or len(tok) > 10 or tok in JP_STOP_TOKENS:
            continue
        # Normalize suffixes like 鳥取県支店 -> 鳥取県
        tok = re.sub(r"(?:支店|店舗)$", "", tok) if len(tok) >= 4 else tok
        if len(tok) >= 2 and tok not in JP_STOP_TOKENS:
            out.append((1, m.start(), tok))
    return out


def _extract_global_story_keywords(full_text: str, beats_ja: list[str]) -> list[str]:
    """Read the ENTIRE article across all paragraphs and rank the true global story backbone keywords."""
    scores: Counter[str] = Counter()
    first_pos: dict[str, int] = {}

    # 1. Exact quoted proper names/brands in 「...」 or 『...』 get HUGE subject boost
    # 2. Dictionary terms (places, brands, specific incidents) across whole article
    dict_all = _extract_dict_terms(full_text)
    for idx, dt in enumerate(dict_all[:10]):
        scores[dt] += 14 if idx == 0 else (10 if idx < 3 else 6)
        first_pos.setdefault(dt, idx * 8)

    # 3. Japanese content nouns across ALL translated beats (Katakana objects like ネズミ & Kanji compounds like 味噌汁/一時閉店)
    beat_presence: Counter[str] = Counter()
    offset = 0
    for b_idx, b_ja in enumerate(beats_ja):
        seen_in_beat: set[str] = set()
        for tier, pos, tok in _extract_ja_tokens(b_ja):
            is_katakana = bool(re.fullmatch(r"[\u30a0-\u30ffー]{2,}", tok))
            weight = 18 if tier == 0 else (7 if is_katakana else 4)
            if b_idx == 0:
                weight += 5
            elif b_idx == 1:
                weight += 3  # Beat 2 often introduces the concrete shocking object (e.g. 味噌汁, ネズミ)
            scores[tok] += weight
            first_pos.setdefault(tok, offset + pos)
            if tok not in seen_in_beat:
                seen_in_beat.add(tok)
                beat_presence[tok] += 1
        offset += len(b_ja) + 50

    for tok, b_cnt in beat_presence.items():
        if b_cnt >= 2:
            scores[tok] += b_cnt * 6

    ranked = sorted(scores.keys(), key=lambda t: (-scores[t], first_pos.get(t, 99999)))
    final: list[str] = []
    for tok in ranked:
        if any(tok == ex or (len(tok) >= 2 and tok in ex) for ex in final):
            continue
        final.append(tok)
        if len(final) >= 6:
            break
    return final


def _extract_beat_specific_keywords(beat_text: str, beat_ja: str, global_kws: list[str]) -> list[str]:
    """Extract keywords specific to THIS beat while preserving alignment with the full article."""
    dict_terms = _extract_dict_terms(beat_text)
    cands: list[tuple[int, int, str]] = []
    for idx, dt in enumerate(dict_terms):
        pos = beat_ja.find(dt)
        cands.append((0, pos if pos >= 0 else 400 + idx, dt))
    for tier, pos, tok in _extract_ja_tokens(beat_ja):
        cands.append((tier, pos, tok))
    cands.sort(key=lambda x: (0 if x[0] == 0 else 1, x[1]))

    beat_kws: list[str] = []
    for _, _, tok in cands:
        if any(tok == ex or (len(tok) >= 2 and tok in ex) for ex in beat_kws):
            continue
        beat_kws.append(tok)
        if len(beat_kws) >= 6:
            break
    return beat_kws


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


def _match_concepts(full_text_blob: str) -> list[tuple[int, dict[str, Any]]]:
    low = full_text_blob.lower()
    matched: list[tuple[int, dict[str, Any]]] = []
    for concept in JP_CONCEPT_BANK:
        hits = 0
        for trig in concept["triggers"]:
            t_low = trig.lower()
            if _has_japanese(t_low):
                if t_low in low:
                    hits += 3
            else:
                if re.search(rf"(?<![\wÀ-ỹ]){re.escape(t_low)}(?![\wÀ-ỹ])", low):
                    hits += 3 if len(t_low) >= 4 else 2
        if hits > 0:
            matched.append((hits, concept))
    matched.sort(key=lambda x: x[0], reverse=True)
    return matched


async def _holistic_smart_analyze(
    content: str,
    beats: list[str],
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool,
    prefer_jp_news: bool,
    raw_shock_mode: bool,
) -> tuple[ArticleUnderstanding, list[ScenePlan]]:
    # 1. Read & translate the ENTIRE article across all beats in parallel
    beats_ja = await _translate_all_beats_ja(beats)
    full_ja = " ".join(beats_ja)

    # 2. Extract GLOBAL story backbone keywords from the WHOLE article
    global_kws = _extract_global_story_keywords(content, beats_ja)
    main_subject = global_kws[0] if global_kws else ""
    global_anchor_2 = " ".join(global_kws[:2]) if len(global_kws) >= 2 else main_subject

    global_concepts = _match_concepts(f"{content} {full_ja}")
    global_theme = global_concepts[0][1]["theme"] if global_concepts else (
        f"Tin Nhật: {' · '.join(global_kws[:3])}" if global_kws else "Tin tức Nhật Bản"
    )

    first_sentence_vi = re.split(r"(?<=[.!?])\s+", beats[0].strip())[0][:160]
    first_sentence_ja = re.split(r"(?<=[。！？])\s*", beats_ja[0].strip())[0][:140] if beats_ja[0] else ""

    understanding = ArticleUnderstanding(
        headline_vi=first_sentence_vi,
        headline_ja=first_sentence_ja,
        story_summary_vi=(
            f"Chủ thể trung tâm: {main_subject or 'Nhật Bản'} | "
            f"Chủ đề: {global_theme} | "
            f"Từ khóa xương sống toàn bài: {' · '.join(global_kws[:5])}"
        ),
        global_keywords=global_kws,
        main_subject=main_subject,
        detected_theme=global_theme,
        total_chars=len(content),
        total_beats=len(beats),
    )

    # 3. Build ScenePlans where EVERY beat inherits the Global Story Anchor (solves pronoun/coreference drift!)
    plans: list[ScenePlan] = []
    for idx, (b_text, b_ja) in enumerate(zip(beats, beats_ja)):
        beat_only_kws = _extract_beat_specific_keywords(b_text, b_ja, global_kws)

        # Merge Global Anchor + Beat-specific detail so paragraph 2,3,4 NEVER lose the main story!
        anchored_kws: list[str] = []
        for k in global_kws[:2] + beat_only_kws + global_kws[2:]:
            if k and not any(k == ex or (len(k) >= 2 and k in ex) for ex in anchored_kws):
                anchored_kws.append(k)
            if len(anchored_kws) >= 6:
                break

        beat_concepts = _match_concepts(f"{b_text} {b_ja}") or global_concepts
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
                    scene_index=idx,
                    scene_text=b_text,
                    core_keywords=anchored_kws[:6],
                    global_keywords=global_kws[:6],
                )
            )

        # Beat-specific new angles (excluding the main subject already in global_anchor)
        new_angles = [k for k in beat_only_kws if k != main_subject and k not in global_kws[:1]]

        # DIRECT QUERY 1: Main Story Subject + Specific Detail of THIS beat + ニュース
        if main_subject and new_angles:
            q1_body = _dedupe_words(f"{main_subject} {' '.join(new_angles[:3])}", max_words=4)
            add_q(
                direct_queries,
                f"{q1_body} {'ニュース' if prefer_jp_news else ''}".strip(),
                "direct",
                f"Neo đúng chủ thể toàn bài ({main_subject}) + chi tiết đoạn {idx + 1} ({' · '.join(new_angles[:3])})",
                "ja",
            )
        elif anchored_kws:
            add_q(
                direct_queries,
                f"{' '.join(anchored_kws[:4])} {'ニュース' if prefer_jp_news else ''}".strip(),
                "direct",
                f"Khớp sát từ khóa cốt lõi toàn bài: {' · '.join(anchored_kws[:4])}",
                "ja",
            )

        # DIRECT QUERY 2: Shock/Real eyewitness angle anchored to Global Story + Beat detail
        if anchored_kws:
            q2_base = _dedupe_words(f"{global_anchor_2} {' '.join(new_angles[:1])}", max_words=3)
            mod = "衝撃 現場 ニュース" if raw_shock_mode else "映像 ニュース"
            add_q(
                direct_queries,
                f"{q2_base} {mod}",
                "direct",
                f"Tìm clip hiện trường thật / bản tin gây sốc đúng vụ việc: {q2_base}",
                "ja",
            )

        # DIRECT QUERY 3: Crisp 2-3 keyword query for TikTok & X Realtime (high hit-rate, zero drift!)
        if len(anchored_kws) >= 2:
            q3_pair = f"{main_subject} {new_angles[0]}" if (main_subject and new_angles) else " ".join(anchored_kws[:2])
            if len(anchored_kws) >= 3 and len(q3_pair.split()) < 3:
                q3_pair = f"{q3_pair} {anchored_kws[2]}"
            add_q(
                direct_queries,
                q3_pair,
                "direct",
                f"Truy vấn cô đọng bám sát chủ đề ({q3_pair}) tối ưu cho TikTok và X",
                "ja",
            )

        # SUBSTITUTE QUERIES (contextual B-roll tightly coupled to the story's real domain)
        if include_substitutes:
            if global_anchor_2:
                add_q(
                    substitute_queries,
                    f"{global_anchor_2} 実態 怒り ニュース" if raw_shock_mode else f"{global_anchor_2} 街の声 ニュース",
                    "substitute",
                    f"Cảnh thật & phản ứng dư luận Nhật xoay quanh đúng vụ việc '{global_anchor_2}'",
                    "ja",
                )
            for _, concept in beat_concepts[:1]:
                for sub_q, sub_reason in concept["substitutes"][:2]:
                    add_q(substitute_queries, sub_q, "substitute", sub_reason, "ja")

        beat_label = " · ".join((new_angles[:2] or anchored_kws[:3]))
        theme_name = beat_concepts[0][1]["theme"] if beat_concepts else global_theme
        plans.append(
            ScenePlan(
                scene_index=idx,
                scene_text=b_text,
                visual_theme=f"{theme_name} ({beat_label})" if beat_label else theme_name,
                translated_ja=b_ja,
                extracted_keywords=anchored_kws,
                direct_queries=direct_queries[:3],
                substitute_queries=substitute_queries[:3] if include_substitutes else [],
            )
        )

    return understanding, plans


def _build_holistic_ai_prompt(
    full_content: str,
    beats: list[str],
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool,
    prefer_jp_news: bool,
    raw_shock_mode: bool,
) -> str:
    shock_instr = (
        "Prioritize RAW, SHOCKING, REAL eyewitness/CCTV/dashcam/news footage (衝撃, 現場, 瞬間, 防犯カメラ, ドラレコ, 怒り, 炎上, 実態, 謝罪会見). "
        "NEVER generate boring 4K walking tours, scenic drones, or generic stock aesthetics."
        if raw_shock_mode
        else "Keep queries faithful to authentic Japanese TV news and real Japanese footage."
    )
    beats_payload = [{"scene_index": i, "scene_text": b} for i, b in enumerate(beats)]
    return f"""You are a master Japanese news producer & footage researcher (YouTube, TikTok, X).
FIRST, read the ENTIRE full news article below holistically to understand the complete story, main subject/brand/person/place, core conflict, and timeline.
SECOND, extract the global story understanding ('understanding') including 4-6 Japanese 'global_keywords' that uniquely identify THIS exact news event.
THIRD, for EACH narrative beat below, resolve all pronouns/references back to the full article's main subject (e.g., if beat 3 says "the company closed 2000 stores", resolve it to "すき家 2000店舗 一時閉店"!), and generate laser-close Japanese search queries!

Rules:
- {"PURE JAPAN ONLY: all footage must be from Japan (日本語)." if japan_only else ""}
- {shock_instr}
- EVERY direct query for EVERY beat MUST stay anchored to the full article's core event/subject (3-5 Japanese keywords max, no quotes/operators).
- {"Substitute queries (2-3 per beat) must be close-context raw Japanese footage/reactions directly usable as cutaways for this exact story, with Vietnamese 'reason'." if include_substitutes else "Return [] for substitute_queries."}
- Return ONLY valid JSON:
{{
  "understanding": {{
    "headline_vi": "1-sentence Vietnamese headline capturing the whole article",
    "headline_ja": "1-sentence Japanese news headline capturing the whole article",
    "story_summary_vi": "2-sentence Vietnamese summary of the entire news story & visual angle",
    "main_subject": "primary Japanese entity/subject (e.g. すき家 or 富士山)",
    "detected_theme": "concise Vietnamese theme",
    "global_keywords": ["kw1", "kw2", "kw3", "kw4", "kw5"]
  }},
  "scenes": [
    {{
      "scene_index": 0,
      "visual_theme": "string in Vietnamese",
      "translated_ja": "concise Japanese summary of this beat WITH resolved subject",
      "extracted_keywords": ["kw1", "kw2", "kw3", "kw4"],
      "direct_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja"}}
      ],
      "substitute_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja"}}
      ]
    }}
  ]
}}

FULL NEWS ARTICLE:
{full_content[:12000]}

NARRATIVE BEATS TO SOURCE:
{json.dumps(beats_payload, ensure_ascii=False)}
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
        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
    }
    async with httpx.AsyncClient(timeout=35.0) as client:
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
        "temperature": 0.25,
    }
    async with httpx.AsyncClient(timeout=40.0) as client:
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
) -> tuple[ArticleUnderstanding, list[ScenePlan], str, list[str]]:
    """Read the ENTIRE news article holistically, extract story backbone & per-beat anchored keywords."""
    beats = split_full_article_into_beats(content, split_scenes=split_scenes, max_beats=6)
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
        prompt = _build_holistic_ai_prompt(
            content, beats, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
        )
        try:
            if settings.ai_provider == "gemini":
                parsed = await _call_gemini(prompt, settings)
                mode_label = f"AI Đọc Hiểu Toàn Bài ({settings.gemini_model or 'gemini-2.5-flash'})"
            else:
                parsed = await _call_openai_compat(prompt, settings)
                mode_label = f"AI Đọc Hiểu Toàn Bài ({settings.openai_model or 'openai-compat'})"

            u_raw = parsed.get("understanding") or {}
            g_kws = [str(k).strip() for k in u_raw.get("global_keywords", []) if str(k).strip()][:6]
            understanding = ArticleUnderstanding(
                headline_vi=str(u_raw.get("headline_vi", beats[0][:140])),
                headline_ja=str(u_raw.get("headline_ja", "")),
                story_summary_vi=str(u_raw.get("story_summary_vi", "")),
                global_keywords=g_kws,
                main_subject=str(u_raw.get("main_subject", g_kws[0] if g_kws else "")),
                detected_theme=str(u_raw.get("detected_theme", "Tin tức Nhật Bản")),
                total_chars=len(content),
                total_beats=len(beats),
            )

            ai_scenes = parsed.get("scenes", [])
            plans: list[ScenePlan] = []
            for idx, btext in enumerate(beats):
                matched = next((s for s in ai_scenes if s.get("scene_index") == idx), None)
                if not matched and idx < len(ai_scenes):
                    matched = ai_scenes[idx]
                if not matched:
                    continue

                ex_kws = [str(k).strip() for k in matched.get("extracted_keywords", []) if str(k).strip()][:6]
                d_qs = [
                    QueryItem(
                        query=str(q.get("query", "")).strip(),
                        match_type="direct",
                        reason=str(q.get("reason", "Khớp trực tiếp nội dung toàn bài")),
                        language=str(q.get("language", "ja")),
                        scene_index=idx,
                        scene_text=btext,
                        core_keywords=ex_kws or g_kws,
                        global_keywords=g_kws,
                    )
                    for q in matched.get("direct_queries", [])
                    if str(q.get("query", "")).strip()
                ][:3]
                s_qs = (
                    [
                        QueryItem(
                            query=str(q.get("query", "")).strip(),
                            match_type="substitute",
                            reason=str(q.get("reason", "Source thay thế sát bối cảnh toàn bài")),
                            language=str(q.get("language", "ja")),
                            scene_index=idx,
                            scene_text=btext,
                            core_keywords=ex_kws or g_kws,
                            global_keywords=g_kws,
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
                        scene_text=btext,
                        visual_theme=str(matched.get("visual_theme", f"Diễn biến {idx + 1}")),
                        translated_ja=str(matched.get("translated_ja", "")),
                        extracted_keywords=ex_kws or g_kws,
                        direct_queries=d_qs,
                        substitute_queries=s_qs,
                    )
                )
            if plans:
                return understanding, plans, mode_label, warnings
        except Exception as exc:
            warnings.append(f"AI fallback sang Full-Article Smart Reader ({type(exc).__name__})")

    understanding, plans = await _holistic_smart_analyze(
        content, beats, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
    )
    return understanding, plans, "Full-Article Reader · Đọc hiểu toàn bài (Free)", warnings
