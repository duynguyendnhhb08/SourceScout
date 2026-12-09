from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

import httpx

from .models import AppSettings, LanguageMode, QueryItem, ScenePlan

# Entity & place dictionary: Vietnamese / Romanized -> Japanese (日本語)
JP_ENTITY_MAP: dict[str, str] = {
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
    "akihabara": "秋葉原",
    "ginza": "銀座",
    "asakusa": "浅草",
    "harajuku": "原宿",
    "ikebukuro": "池袋",
    "núi phú sĩ": "富士山",
    "phú sĩ": "富士山",
    "fuji": "富士山",
    "shinkansen": "新幹線",
    "tàu siêu tốc": "新幹線",
    "đồng yên": "円",
    "yên nhật": "円",
    "yen": "円",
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
    "muji": "無印良品",
    "jr": "JR",
    "nhk": "NHK",
    "thủ tướng nhật": "首相 日本",
    "chính phủ nhật": "日本政府",
    "ngân hàng nhật bản": "日銀",
    "boj": "日銀",
    "thực tập sinh": "技能実習生",
    "tokutei": "特定技能",
    "kỹ năng đặc định": "特定技能",
    "du học sinh": "留学生 日本",
    "người việt tại nhật": "ベトナム人 日本",
    "người nước ngoài": "外国人 日本",
    "cảnh sát nhật": "日本 警察",
    "cứu hỏa": "消防 日本",
    "yakuza": "暴力団",
    "izakaya": "居酒屋",
    "ramen": "ラーメン",
    "sushi": "寿司",
    "wagyu": "和牛",
    "matcha": "抹茶",
    "hoa anh đào": "桜 日本",
    "sakura": "桜 日本",
    "onsen": "温泉 日本",
    "suối nước nóng": "温泉 日本",
    "akiya": "空き家 日本",
    "nhà bỏ hoang": "空き家 日本",
    "hikikomori": "ひきこもり",
    "karoshi": "過労死",
    "black company": "ブラック企業",
    "công ty đen": "ブラック企業",
    "anime": "アニメ 日本",
    "manga": "漫画 日本",
    "idol": "アイドル 日本",
    "sumo": "相撲",
    "koushien": "甲子園",
}

# Pure Japan-News & Japan-B-Roll concept bank (all direct & substitute queries are 100% Japan-grounded!)
JP_CONCEPT_BANK: list[dict[str, Any]] = [
    {
        "triggers": ["yên", "tỷ giá", "lạm phát", "tăng giá", "vật giá", "giá gạo", "gạo", "siêu thị", "đắt đỏ", "chi tiêu", "円安", "物価高", "値上げ", "コメ", "スーパー"],
        "theme": "Kinh tế Nhật: Đồng Yên & Vật giá leo thang",
        "direct_ja": "物価高 値上げ スーパー ニュース 日本",
        "direct_en": "Japan inflation weak yen supermarket news",
        "substitutes": [
            ("日本 スーパー 買い物 物価高 値札 ニュース", "B-roll người Nhật đi siêu thị, cận cảnh bảng giá thực phẩm tăng — dùng cho mọi tin vật giá/lạm phát"),
            ("円安 為替 ボード 東京 ニュース 映像", "Cảnh bảng tỷ giá đồng Yên/USD & phố tài chính Tokyo làm nền cho tin kinh tế Nhật"),
            ("日本の買い物客 商店街 街の声 インタビュー", "Cảnh phố mua sắm (Shotengai) và phản ứng người dân Nhật để cắt xen khi phân tích đời sống"),
        ],
    },
    {
        "triggers": ["du lịch", "du khách", "quá tải", "khách nước ngoài", "inbound", "overtourism", "sân bay", "narita", "haneda", "kyoto", "phú sĩ", "インバウンド", "オーバーツーリズム", "観光客", "外国人観光客"],
        "theme": "Du lịch Nhật Bản & Quá tải du khách (Overtourism)",
        "direct_ja": "オーバーツーリズム 外国人観光客 ニュース 日本",
        "direct_en": "Japan overtourism foreign tourists news footage",
        "substitutes": [
            ("京都 清水寺 嵐山 観光客 混雑 映像", "B-roll phố cổ Kyoto đông nghẹt du khách — thay thế cực chuẩn cho mọi tin quá tải du lịch"),
            ("浅草 渋谷 外国人観光客 街歩き 4K", "Cảnh du khách quốc tế đi dạo Asakusa/Shibuya tạo bối cảnh inbound tại Nhật"),
            ("成田空港 羽田空港 到着ロビー 外国人 ニュース", "Cảnh sân bay Narita/Haneda đông đúc thay thế cho đoạn nói về lượng khách tăng kỷ lục"),
        ],
    },
    {
        "triggers": ["động đất", "sóng thần", "bão", "núi lửa", "thiên tai", "cảnh báo", "lũ lụt", "tuyết", "nắng nóng", "sốc nhiệt", "地震", "津波", "台風", "猛暑", "熱中症", "災害"],
        "theme": "Thiên tai, Thời tiết & Cảnh báo tại Nhật Bản",
        "direct_ja": "日本 地震 台風 災害 ニュース 映像",
        "direct_en": "Japan earthquake typhoon weather alert news",
        "substitutes": [
            ("東京 猛暑 街歩き 日傘 ニュース 映像", "B-roll người dân Tokyo dưới thời tiết khắc nghiệt dùng cho tin thời tiết/khí hậu Nhật"),
            ("日本 緊急地震速報 防災 避難 ニュース", "Cảnh bảng cảnh báo thiên tai/phòng chống thiên tai Nhật Bản dùng minh họa an toàn"),
            ("日本 河川 増水 大雨 気象庁 ニュース", "Cảnh thời tiết xấu/cơ quan khí tượng Nhật Bản (JMA) làm B-roll thời sự"),
        ],
    },
    {
        "triggers": ["lao động", "thiếu nhân lực", "tuyển dụng", "thực tập sinh", "tokutei", "lương", "tăng ca", "làm thêm giờ", "công ty nhật", "sa thải", "thất nghiệp", "nhân viên", "văn phòng", "人手不足", "残業", "給料", "会社員", "サラリーマン", "就職", "ブラック企業"],
        "theme": "Thị trường lao động, Công sở & Thiếu nhân lực Nhật",
        "direct_ja": "日本 人手不足 賃上げ 働き方 ニュース",
        "direct_en": "Japan labor shortage salaryman work culture news",
        "substitutes": [
            ("東京 サラリーマン 通勤 ラッシュ 品川駅 映像", "Cảnh nhân viên công sở Nhật (Salaryman) đi làm giờ cao điểm ở ga Shinagawa/Tokyo — B-roll kinh điển về lao động Nhật"),
            ("東京 オフィスビル 夜景 残業 街並み 4K", "Tòa nhà văn phòng Tokyo sáng đèn ban đêm thay thế cho đoạn nói về áp lực/tăng ca tại Nhật"),
            ("日本 工場 建設現場 外国人労働者 ニュース", "B-roll công trường/nhà máy và lao động nước ngoài tại Nhật cho tin thiếu nhân lực/thực tập sinh"),
        ],
    },
    {
        "triggers": ["cảnh sát", "bắt giữ", "tội phạm", "trộm cắp", "lừa đảo", "vụ án", "bạo lực", "vi phạm", "luật mới", "phạt", "tòa án", "逮捕", "事件", "警察", "詐欺", "窃盗", "法律"],
        "theme": "An ninh, Pháp luật & Vụ án tại Nhật Bản",
        "direct_ja": "日本 逮捕 事件 警察 ニュース 映像",
        "direct_en": "Japan police arrest crime news footage",
        "substitutes": [
            ("日本 パトカー サイレン 警察署 夜景 映像", "B-roll xe cảnh sát Nhật (Patocar) / đồn cảnh sát Tokyo dùng che cắt cực hợp cho tin pháp luật/vụ án"),
            ("警視庁 霞が関 裁判所 外観 ニュース 映像", "Cảnh Sở Cảnh sát Tokyo (Keishicho) hoặc Tòa án Nhật làm nền khi giải thích điều luật/xét xử"),
            ("歌舞伎町 新宿 夜 パトロール 街並み", "Cảnh phố đêm Shinjuku/Kabukicho tạo không khí cho tin an ninh trật tự đô thị Nhật"),
        ],
    },
    {
        "triggers": ["giao thông", "xe đạp", "tàu điện", "shinkansen", "tai nạn", "bằng lái", "ô tô", "taxi", "đường sắt", "jr", "交通", "自転車", "電車", "事故", "新幹線", "運転免許"],
        "theme": "Giao thông, Đường sắt & Luật giao thông Nhật",
        "direct_ja": "日本 交通 電車 自転車 ルール ニュース",
        "direct_en": "Japan traffic train bicycle law news",
        "substitutes": [
            ("東京 電車 山手線 ホーム 通勤 映像 4K", "B-roll tàu điện JR Yamanote / sân ga Tokyo cho mọi tin giao thông công cộng Nhật"),
            ("日本 自転車 通勤 街中 交通ルール ニュース", "Cảnh người Nhật đi xe đạp ngoài phố — thay thế trực quan cho tin phạt/luật xe đạp Nhật"),
            ("東京 首都高 高速道路 車載 タイムラプス", "Cảnh đường cao tốc Shuto Tokyo cho tin ô tô, taxi, vận tải Nhật"),
        ],
    },
    {
        "triggers": ["dân số", "già hóa", "người già", "tỷ lệ sinh", "ít con", "kết hôn", "độc thân", "cô đơn", "chết cô độc", "hưu trí", "少子化", "高齢化", "孤独死", "結婚", "人口減少"],
        "theme": "Già hóa dân số, Tỷ lệ sinh thấp & Xã hội Nhật",
        "direct_ja": "日本 少子化 高齢化 人口減少 ニュース",
        "direct_en": "Japan aging population low birthrate news",
        "substitutes": [
            ("日本 高齢者 商店街 巣鴨 街並み ニュース", "Cảnh người cao tuổi Nhật tại khu phố Sugamo/chợ truyền thống — B-roll chuẩn cho tin già hóa dân số"),
            ("日本 地方 過疎化 シャッター商店街 映像", "Cảnh phố mua sắm đóng cửa (Shutter-dori) ở vùng quê Nhật minh họa suy giảm dân số"),
            ("東京 若者 街頭インタビュー 渋谷 ニュース", "Cảnh giới trẻ Nhật đi bộ & phỏng vấn đường phố Shibuya cho tin hôn nhân/tỷ lệ sinh"),
        ],
    },
    {
        "triggers": ["nhà ở", "bất động sản", "nhà bỏ hoang", "akiya", "thuê nhà", "chung cư", "giá nhà", "xây dựng", "空き家", "不動産", "マンション", "家賃"],
        "theme": "Nhà ở, Bất động sản & Nhà bỏ hoang (Akiya) Nhật",
        "direct_ja": "日本 空き家 不動産 マンション 価格 ニュース",
        "direct_en": "Japan akiya abandoned house real estate news",
        "substitutes": [
            ("日本 住宅街 戸建て 空き家 街並み 映像", "B-roll khu dân cư nhà riêng/nhà cũ Nhật Bản thay thế trực quan cho tin bất động sản/Akiya"),
            ("東京 タワーマンション 湾岸 ドローン 映像", "Cảnh chung cư cao cấp Tokyo Bay làm B-roll khi nói về giá nhà tăng ở trung tâm"),
        ],
    },
    {
        "triggers": ["công nghệ", "ai", "robot", "xe điện", "bán dẫn", "chip", "startup", "điện thoại", "mạng xã hội", "tiktok", "youtube", "ロボット", "半導体", "テクノロジー", "SNS"],
        "theme": "Công nghệ, Robot & Bán dẫn Nhật Bản",
        "direct_ja": "日本 AI ロボット 最新技術 ニュース",
        "direct_en": "Japan technology AI robot semiconductor news",
        "substitutes": [
            ("日本 ロボット 配膳 カフェ 介護 最新 映像", "B-roll robot phục vụ/chăm sóc người già tại Nhật — thay thế cực sát bối cảnh công nghệ Nhật"),
            ("秋葉原 東京 電気街 ネオン 夜景 4K", "Cảnh phố điện tử Akihabara Tokyo làm nền cho tin công nghệ/điện tử Nhật"),
            ("東京 スマホ 歩く人 渋谷 SNS ニュース", "Cảnh người Nhật dùng smartphone trên phố Tokyo cho tin mạng xã hội/AI"),
        ],
    },
    {
        "triggers": ["konbini", "cửa hàng tiện lợi", "ẩm thực", "đồ ăn", "ramen", "sushi", "nhà hàng", "quán ăn", "cà phê", "thực phẩm", "ngộ độc", "コンビニ", "飲食店", "ラーメン", "寿司", "グルメ"],
        "theme": "Ẩm thực, Konbini & Ngành F&B Nhật Bản",
        "direct_ja": "日本 コンビニ 飲食店 グルメ ニュース",
        "direct_en": "Japan konbini restaurant food industry news",
        "substitutes": [
            ("日本のコンビニ 店内 夜景 セブン ローソン 4K", "B-roll cửa hàng tiện lợi Nhật (Konbini) sáng đèn ban đêm cho tin bán lẻ/tiêu dùng Nhật"),
            ("東京 居酒屋 横丁 飲食店 夜景 街歩き", "Cảnh con hẻm quán ăn Izakaya Nhật (Omoide Yokocho/Shinjuku) cho tin F&B/đời sống"),
            ("日本 ラーメン 寿司 厨房 調理 映像", "Cận cảnh chế biến món ăn Nhật dùng làm B-roll ẩm thực"),
        ],
    },
    {
        "triggers": ["học sinh", "sinh viên", "trường học", "giáo dục", "đại học", "thi cử", "du học", "bắt nạt", "学校", "教育", "大学", "受験", "いじめ", "学生"],
        "theme": "Giáo dục, Học sinh & Đời sống học đường Nhật",
        "direct_ja": "日本 学校 教育 学生 ニュース",
        "direct_en": "Japan school students education news",
        "substitutes": [
            ("日本 高校生 登校 通学路 制服 街並み", "B-roll học sinh Nhật mặc đồng phục đi học trên phố — thay thế chuẩn không khí học đường Nhật"),
            ("日本 大学 キャンパス 図書館 授業 映像", "Cảnh khuôn viên đại học Nhật Bản cho tin sinh viên/du học sinh"),
        ],
    },
    {
        "triggers": ["y tế", "bệnh viện", "bác sĩ", "dịch bệnh", "cúm", "sức khỏe", "thuốc", "bảo hiểm", "病院", "医療", "感染症", "インフルエンザ", "健康"],
        "theme": "Y tế, Bệnh viện & Sức khỏe cộng đồng Nhật",
        "direct_ja": "日本 医療 病院 感染症 ニュース",
        "direct_en": "Japan hospital healthcare medical news",
        "substitutes": [
            ("日本 病院 救急車 医療現場 ニュース 映像", "B-roll bệnh viện/xe cấp cứu Nhật Bản dùng cho tin y tế & dịch bệnh"),
            ("日本 薬局 ドラッグストア 買い物 映像", "Cảnh hiệu thuốc Drugstore Nhật Bản cho tin thuốc men/sức khỏe tiêu dùng"),
        ],
    },
    {
        "triggers": ["chính trị", "thủ tướng", "bầu cử", "quốc hội", "thuế", "chính sách", "ngoại giao", "quốc phòng", "政治", "首相", "選挙", "国会", "増税", "防衛"],
        "theme": "Chính trị, Chính sách & Quốc hội Nhật Bản",
        "direct_ja": "日本 国会 政治 政策 ニュース",
        "direct_en": "Japan parliament politics government policy news",
        "substitutes": [
            ("国会議事堂 東京 永田町 外観 ニュース 映像", "Cảnh Tòa nhà Quốc hội Nhật Bản (Nagatacho) — B-roll chuẩn đài truyền hình cho tin chính sách/thuế"),
            ("首相官邸 記者会見 ニュース 日本", "Cảnh Phủ Thủ tướng Nhật / họp báo chính phủ làm nền cho đoạn trích phát biểu chính sách"),
        ],
    },
    {
        "triggers": ["anime", "manga", "game", "nintendo", "pokemon", "idol", "jpop", "phim", "văn hóa", "lễ hội", "アニメ", "漫画", "ゲーム", "文化", "祭り"],
        "theme": "Văn hóa đại chúng, Anime & Giải trí Nhật",
        "direct_ja": "日本 アニメ 漫画 エンタメ ニュース",
        "direct_en": "Japan anime manga pop culture news",
        "substitutes": [
            ("秋葉原 池袋 アニメ 看板 街並み 4K", "B-roll phố Akihabara/Ikebukuro tràn ngập biển hiệu Anime/Manga"),
            ("日本 神社 祭り 提灯 伝統文化 映像 4K", "Cảnh đền thờ/lễ hội truyền thống Nhật cho tin văn hóa"),
        ],
    },
    {
        "triggers": ["gấu", "động vật", "thú cưng", "mèo", "chó", "hươu", "nara", "môi trường", "rác", "クマ", "熊", "動物", "鹿", "環境", "ゴミ"],
        "theme": "Động vật, Thiên nhiên & Môi trường Nhật Bản",
        "direct_ja": "日本 クマ 出没 動物 ニュース 映像",
        "direct_en": "Japan wildlife bear nature environment news",
        "substitutes": [
            ("日本 山間部 森林 集落 ドローン 映像", "Cảnh vùng núi/làng quê Nhật Bản làm B-roll cho tin gấu xuất hiện hoặc môi trường"),
            ("日本 街 ゴミ分別 清掃 街並み", "Cảnh đường phố sạch sẽ / phân loại rác tại Nhật Bản"),
        ],
    },
]

VI_STOPWORDS = {
    "và", "của", "là", "có", "trong", "cho", "với", "để", "một", "những", "các",
    "được", "này", "đó", "khi", "thì", "nhưng", "mà", "như", "từ", "đến", "về",
    "trên", "dưới", "tại", "bởi", "vì", "nếu", "đã", "đang", "sẽ", "không", "chỉ",
    "rất", "quá", "lại", "cũng", "vẫn", "người", "việc", "cách", "làm", "tôi", "bạn",
    "chúng", "ta", "họ", "nó", "mình", "hay", "hoặc", "nhiều", "ít", "hơn", "nhất",
    "vào", "ra", "lên", "xuống", "qua", "theo", "sau", "trước", "giữa", "bị", "do",
    "nên", "thế", "nào", "sao", "gì", "ai", "đâu", "bao", "nhiêu", "muốn", "cần",
    "phải", "thể", "biết", "thấy", "đi", "lấy", "dùng", "đưa", "tất", "cả", "mới",
    "đây", "vừa", "khiến", "rằng", "theo", "nhiều", "ngay", "hiện", "nay", "đang",
}

EN_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "your",
    "have", "will", "would", "could", "should", "they", "them", "their", "what",
    "when", "where", "which", "while", "there", "here", "been", "being", "were",
    "just", "more", "most", "very", "some", "many", "much", "make", "made", "like",
    "need", "want", "how", "why", "who", "are", "was", "not", "but", "can", "all",
}


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d").replace("Đ", "D")


def _has_japanese(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", text))


def split_into_scenes(content: str, split_scenes: bool = True, max_scenes: int = 5) -> list[str]:
    text = content.strip()
    if not text:
        return []
    if not split_scenes or len(text) < 95:
        return [re.sub(r"\s+", " ", text)]

    # Split news article into beats: paragraphs, bullet/numbered lines, or Japanese/Latin sentence groups
    raw_chunks = re.split(r"\n\s*\n|\n(?=\s*(?:[-*•]|\d+[.)]|đoạn\s*\d+|cảnh\s*\d+|scene\s*\d+))", text, flags=re.IGNORECASE)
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


def _extract_jp_entities(scene_text: str) -> list[str]:
    """Translate known Vietnamese/Romanized Japan entities (cities, brands, terms) into Japanese."""
    low = scene_text.lower()
    asc = _strip_accents(low)
    found: list[str] = []
    seen: set[str] = set()

    # Check longest keys first so "núi phú sĩ" matches before "phú sĩ"
    for key in sorted(JP_ENTITY_MAP.keys(), key=len, reverse=True):
        val = JP_ENTITY_MAP[key]
        k_asc = _strip_accents(key)
        matched = False
        if len(key) <= 3:
            if re.search(rf"\b{re.escape(key)}\b", low):
                matched = True
        else:
            if key in low or k_asc in asc:
                matched = True
        if matched and val not in seen:
            seen.add(val)
            found.append(val)
        if len(found) >= 4:
            break
    return found


def _extract_core_keywords(scene_text: str, max_words: int = 6) -> str:
    if _has_japanese(scene_text):
        # Extract meaningful Japanese phrases / numbers / Latin acronyms
        parts = re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9faf\u30a0-\u30ff]{2,}", scene_text)
        uniq = list(dict.fromkeys(parts))[:max_words]
        if uniq:
            return " ".join(uniq)

    cleaned = re.sub(r"[^\w\sÀ-ỹ\-]", " ", scene_text)
    tokens = [t.strip() for t in cleaned.split() if len(t.strip()) >= 2]
    kept: list[str] = []
    seen: set[str] = set()
    for t in tokens:
        tl = t.lower()
        is_acronym = t.isupper() and len(t) >= 2 and t.isalpha()
        if not is_acronym and (tl in VI_STOPWORDS or tl in EN_STOPWORDS):
            continue
        if tl not in seen:
            seen.add(tl)
            kept.append(t)
        if len(kept) >= max_words:
            break
    return " ".join(kept) if kept else scene_text[:60].strip()


def _heuristic_analyze_scene(
    scene_index: int,
    scene_text: str,
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool = True,
    prefer_jp_news: bool = True,
) -> ScenePlan:
    lower_text = scene_text.lower()
    ascii_text = _strip_accents(lower_text)
    is_jp_input = _has_japanese(scene_text)

    jp_entities = _extract_jp_entities(scene_text)
    core_kw = _extract_core_keywords(scene_text, max_words=5)

    # Match Japan news & B-roll concepts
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
        qn = re.sub(r"\s+", " ", q).strip()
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
            )
        )

    news_suffix = "ニュース" if prefer_jp_news else "映像"
    non_generic_entities = [e for e in jp_entities if e != "日本"]

    # 1. DIRECT QUERIES (Japan-grounded!)
    if is_jp_input:
        add_q(
            direct_queries,
            f"{core_kw} {news_suffix}",
            "direct",
            "Tìm thẳng bản tin / clip gốc tiếng Nhật khớp nội dung bạn viết",
            "ja",
        )

    if matched_concepts:
        top_c = matched_concepts[0][1]
        ent_prefix = " ".join(non_generic_entities[:2])
        ja_direct = f"{ent_prefix} {top_c['direct_ja']}".strip() if ent_prefix else top_c["direct_ja"]
        add_q(
            direct_queries,
            ja_direct,
            "direct",
            f"Bản tin thời sự tiếng Nhật sát chủ đề ({top_c['theme']})" + (f" tại {ent_prefix}" if ent_prefix else ""),
            "ja",
        )
        if language_mode in ("ja_en", "both", "en"):
            add_q(
                direct_queries,
                top_c["direct_en"],
                "direct",
                f"Clip thời sự/phóng sự tiếng Anh về Nhật Bản ({top_c['theme']})",
                "en",
            )
    elif non_generic_entities:
        ent_str = " ".join(non_generic_entities[:3])
        add_q(
            direct_queries,
            f"{ent_str} 日本 {news_suffix}",
            "direct",
            f"Tìm tin tức & clip gốc tiếng Nhật xoay quanh: {ent_str}",
            "ja",
        )
    else:
        add_q(
            direct_queries,
            f"日本 {core_kw} ニュース" if japan_only else core_kw,
            "direct",
            "Tìm clip tin tức liên quan trực tiếp đến đoạn tin của bạn",
            "ja" if japan_only else "vi",
        )

    if language_mode in ("ja_vi", "both", "vi") and not is_jp_input:
        vi_q = core_kw if ("nhật" in core_kw.lower() or not japan_only) else f"{core_kw} Nhật Bản"
        add_q(
            direct_queries,
            vi_q,
            "direct",
            "Tìm video phân tích/tin tức tiếng Việt về chủ đề Nhật Bản này để tham khảo thêm góc quay",
            "vi",
        )

    # 2. SUBSTITUTE / EQUIVALENT JAPAN B-ROLL QUERIES
    if include_substitutes:
        for _, concept in matched_concepts[:2]:
            for sub_q, sub_reason in concept["substitutes"][:2]:
                add_q(substitute_queries, sub_q, "substitute", sub_reason, "ja")

        # If specific city/location detected, add authentic Japanese city B-roll substitute
        if non_generic_entities and len(substitute_queries) < 3:
            city = non_generic_entities[0]
            add_q(
                substitute_queries,
                f"{city} 街並み 4K 映像 日本",
                "substitute",
                f"Cảnh đường phố & bối cảnh thực tế tại {city} (Nhật Bản) dùng làm B-roll mở cảnh hoặc che cắt",
                "ja",
            )

        # Fallback authentic Japan B-roll so every news beat gets pure-Japan visual substitutes
        if len(substitute_queries) < 2:
            add_q(
                substitute_queries,
                "東京 渋谷 街並み 人混み 4K 映像",
                "substitute",
                "B-roll đường phố Tokyo / dòng người Nhật Bản — cảnh nền an toàn cho mọi bản tin xã hội Nhật",
                "ja",
            )
            add_q(
                substitute_queries,
                "日本 街の声 ニュース 街頭 映像",
                "substitute",
                "Cảnh đời sống đường phố Nhật phong cách bản tin thời sự truyền hình",
                "ja",
            )

    visual_theme = (
        matched_concepts[0][1]["theme"]
        if matched_concepts
        else (f"Tin Nhật Bản: {' · '.join(non_generic_entities[:2])}" if non_generic_entities else f"Đoạn tin Nhật Bản {scene_index + 1}")
    )

    return ScenePlan(
        scene_index=scene_index,
        scene_text=scene_text,
        visual_theme=visual_theme,
        direct_queries=direct_queries[:3],
        substitute_queries=substitute_queries[:3] if include_substitutes else [],
    )


def _build_ai_prompt(
    scenes: list[str],
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool,
    prefer_jp_news: bool,
) -> str:
    lang_instr = {
        "ja": "Output ALL search queries in natural Japanese (日本語) as used on Japanese YouTube news channels (ANN, TBS NEWS DIG, FNN, NTV, NHK), Japanese TikTok, and Japanese X.",
        "ja_en": "Output primary queries in natural Japanese (日本語) for authentic Japanese news/footage, plus at most 1 concise English query explicitly anchored to 'Japan' when helpful.",
        "ja_vi": "Output primary queries in natural Japanese (日本語) for authentic Japanese footage, plus 1 concise Vietnamese query about Japan.",
        "both": "Mix natural Japanese (日本語) and English queries anchored to Japan.",
        "vi": "Prefer Vietnamese queries about Japan plus Japanese keywords when needed.",
        "en": "Output concise English queries explicitly anchored to Japan.",
    }[language_mode]

    jp_strict = (
        "CRITICAL DOMAIN CONSTRAINT: The creator produces PURE JAPAN CONTENT (tin tức thuần Nhật Bản). "
        "Every single direct AND substitute query MUST produce visuals filmed in JAPAN (Japanese streets, Japanese news broadcasts, Japanese people, yen, konbini, trains, Tokyo/Osaka/Kyoto, etc.). "
        "NEVER suggest Western/American generic stock footage."
        if japan_only
        else ""
    )

    news_focus = (
        "Prioritize Japanese TV news clip keywords (e.g., ニュース, 映像, 記者会見, 街の声, 解説) for direct queries so YouTube returns real Japanese news footage."
        if prefer_jp_news
        else ""
    )

    sub_instr = (
        "For EACH news beat/scene, generate 2-3 'substitute_queries' in Japanese (日本語): authentic Japanese B-roll, "
        "location establishing shots, atmospheric street/office/supermarket/station scenes in Japan, or parallel Japanese real-world footage "
        "that an editor can cut in seamlessly when exact event footage is unavailable. "
        "Each substitute MUST have a concise Vietnamese 'reason' explaining HOW it substitutes for that news beat."
        if include_substitutes
        else "Return an empty array [] for substitute_queries."
    )

    scenes_payload = [{"scene_index": i, "scene_text": s} for i, s in enumerate(scenes)]
    return f"""You are a senior Japanese news video editor and multi-platform footage researcher (YouTube, TikTok, X).
The user wrote a news article/script (in Vietnamese or Japanese) for a PURE JAPAN content channel.
Analyze each news beat/paragraph and create sharp search queries to find the most suitable footage and equivalent B-roll.

Rules:
- {jp_strict}
- {news_focus}
- {lang_instr}
- Queries MUST be short (3-6 keywords), concrete, visual, and realistic for YouTube/TikTok/X search (no quotes, no boolean operators).
- Translate Vietnamese concepts, places, brands, and events accurately into Japanese news terminology (e.g., đồng Yên yếu -> 円安, quá tải du lịch -> オーバーツーリズム, tăng giá -> 物価高 値上げ, thiếu nhân lực -> 人手不足, nhà bỏ hoang -> 空き家).
- For EACH beat, generate 2 'direct_queries' (finding exact Japanese news/event footage) with a short Vietnamese 'reason'.
- {sub_instr}
- Write 'visual_theme' in concise Vietnamese (4-9 words).
- Return ONLY valid JSON matching this exact schema:
{{
  "scenes": [
    {{
      "scene_index": 0,
      "visual_theme": "string in Vietnamese",
      "direct_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja|en|vi"}}
      ],
      "substitute_queries": [
        {{"query": "string", "reason": "string in Vietnamese", "language": "ja|en|vi"}}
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
        "generationConfig": {
            "temperature": 0.35,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, params={"key": settings.gemini_api_key.strip()}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json_block(text)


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
        "temperature": 0.35,
    }
    async with httpx.AsyncClient(timeout=35.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    text = data["choices"][0]["message"]["content"]
    return _extract_json_block(text)


async def analyze_content(
    content: str,
    settings: AppSettings,
    include_substitutes: bool = True,
    split_scenes: bool = True,
    language_mode: LanguageMode = "ja_en",
    japan_only: bool = True,
    prefer_jp_news: bool = True,
) -> tuple[list[ScenePlan], str, list[str]]:
    """Return (scene_plans, mode_label, warnings)."""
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
        prompt = _build_ai_prompt(scenes_text, include_substitutes, language_mode, japan_only, prefer_jp_news)
        try:
            if settings.ai_provider == "gemini":
                parsed = await _call_gemini(prompt, settings)
                mode_label = f"AI Japan News ({settings.gemini_model or 'gemini-2.5-flash'})"
            else:
                parsed = await _call_openai_compat(prompt, settings)
                mode_label = f"AI Japan News ({settings.openai_model or 'openai-compat'})"

            ai_scenes = parsed.get("scenes", [])
            plans: list[ScenePlan] = []
            for idx, stext in enumerate(scenes_text):
                matched = next((s for s in ai_scenes if s.get("scene_index") == idx), None)
                if not matched and idx < len(ai_scenes):
                    matched = ai_scenes[idx]
                if not matched:
                    plans.append(
                        _heuristic_analyze_scene(
                            idx, stext, include_substitutes, language_mode, japan_only, prefer_jp_news
                        )
                    )
                    continue

                d_qs = [
                    QueryItem(
                        query=str(q.get("query", "")).strip(),
                        match_type="direct",
                        reason=str(q.get("reason", "Clip tin tức Nhật khớp trực tiếp đoạn tin")),
                        language=str(q.get("language", "ja")),
                        scene_index=idx,
                        scene_text=stext,
                    )
                    for q in matched.get("direct_queries", [])
                    if str(q.get("query", "")).strip()
                ][:3]

                s_qs = (
                    [
                        QueryItem(
                            query=str(q.get("query", "")).strip(),
                            match_type="substitute",
                            reason=str(q.get("reason", "Source B-roll thuần Nhật thay thế tương đương")),
                            language=str(q.get("language", "ja")),
                            scene_index=idx,
                            scene_text=stext,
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
                        direct_queries=d_qs,
                        substitute_queries=s_qs,
                    )
                )
            if plans:
                return plans, mode_label, warnings
        except Exception as exc:
            warnings.append(f"AI analyzer fallback sang Free Japan Smart ({type(exc).__name__}: {str(exc)[:110]})")

    plans = [
        _heuristic_analyze_scene(i, s, include_substitutes, language_mode, japan_only, prefer_jp_news)
        for i, s in enumerate(scenes_text)
    ]
    return plans, "Free Japan News Smart (Zero-Key)", warnings
