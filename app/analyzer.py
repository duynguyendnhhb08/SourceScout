from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

import httpx

from .models import AppSettings, LanguageMode, QueryItem, ScenePlan

# Fine-grained Vietnamese/English -> Japanese news & incident term translator
# Captures SPECIFIC entities, actions, controversies, numbers & objects so queries stay laser-close to the article!
JP_TERM_MAP: dict[str, str] = {
    # Places & landmarks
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
    # Brands / institutions
    "shinkansen": "新幹線",
    "tàu siêu tốc": "新幹線",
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
    "mcdonald": "マクドナルド 日本",
    "jr": "JR",
    "nhk": "NHK",
    "boj": "日銀",
    "ngân hàng nhật bản": "日銀",
    "thủ tướng nhật": "首相 日本",
    "chính phủ nhật": "日本政府",
    # Specific viral / shocking news objects & events
    "giá gạo": "コメ価格 高騰",
    "thiếu gạo": "令和の米騒動 コメ不足",
    "gạo dự trữ": "備蓄米",
    "gạo": "コメ",
    "siêu thị": "スーパー",
    "hàng giảm giá": "半額シール 値引き",
    "tăng giá": "値上げ 物価高",
    "vật giá": "物価高",
    "lạm phát": "物価高 インフレ",
    "đồng yên": "円安",
    "yên giảm": "円安 急落",
    "yên yếu": "円安",
    "yên nhật": "円",
    "xe buýt": "市バス バス",
    "quá tải": "大混雑 限界",
    "du khách": "外国人観光客",
    "khách nước ngoài": "外国人観光客",
    "khách du lịch": "観光客",
    "chặn tầm nhìn": "黒い幕 富士山",
    "hàng rào": "黒い幕 立ち入り禁止",
    "chụp ảnh": "迷惑撮影 撮影スポット",
    "xả rác": "ポイ捨て ゴミ問題",
    "trèo rào": "侵入 迷惑行為",
    "phá hoại": "器物損壊 迷惑行為",
    "liếm chai": "ペロペロ 迷惑動画",
    "bẩn": "不衛生 異物混入",
    "ngộ độc": "食中毒",
    "dị vật": "異物混入",
    "chuột": "ネズミ 異物混入",
    "thực tập sinh": "技能実習生",
    "kỹ năng đặc định": "特定技能",
    "tokutei": "特定技能",
    "bỏ trốn": "失踪 技能実習生",
    "nợ lương": "賃金未払い ブラック企業",
    "thiếu nhân lực": "人手不足 深刻",
    "thiếu lao động": "人手不足 倒産",
    "phá sản": "倒産 閉店",
    "đóng cửa": "閉店 廃業",
    "sa thải": "リストラ 解雇",
    "tăng ca": "残業 過労",
    "làm thêm giờ": "残業 過労死",
    "công ty đen": "ブラック企業",
    "black company": "ブラック企業",
    "karoshi": "過労死",
    "áp lực": "ストレス 限界",
    "tự tử": "自殺 過労",
    "cô đơn": "孤独 孤独死",
    "chết cô độc": "孤独死",
    "hikikomori": "引きこもり",
    "nhà bỏ hoang": "空き家 放置",
    "akiya": "空き家",
    "già hóa": "高齢化 超高齢社会",
    "tỷ lệ sinh": "少子化 異次元",
    "người già": "高齢者",
    "cảnh sát": "警察 逮捕",
    "bắt giữ": "逮捕 現行犯",
    "truy đuổi": "逃走 追跡 パトカー",
    "trộm cắp": "窃盗 万引き 防犯カメラ",
    "cướp": "強盗 闇バイト",
    "lừa đảo": "詐欺 特殊詐欺",
    "bạo lực": "暴行 喧嘩",
    "đâm": "刺殺 通り魔 事件",
    "án mạng": "殺人事件 現場",
    "tấn công": "襲撃 事件",
    "yakuza": "暴力団 ヤクザ",
    "tai nạn": "事故 ドラレコ 瞬間",
    "đâm xe": "暴走 衝突 事故",
    "tài xế già": "高齢者 暴走 逆走",
    "đi ngược chiều": "逆走 危険運転",
    "xe đạp": "自転車 違反 取り締まり",
    "nghe điện thoại": "ながらスマホ 罰則",
    "phạt tiền": "反則金 厳罰化",
    "luật mới": "法改正 厳罰化",
    "tàu điện": "電車 満員電車 遅延",
    "nhảy tàu": "人身事故 電車",
    "quấy rối": "痴漢 逮捕",
    "động đất": "地震 揺れ 瞬間",
    "sóng thần": "津波 避難 警報",
    "bão": "台風 暴風 被害",
    "lũ lụt": "冠水 洪水 氾濫",
    "sạt lở": "土砂崩れ 瞬間",
    "cháy": "火災 炎上 現場",
    "nắng nóng": "猛暑 酷暑 熱中症",
    "tuyết rơi": "大雪 立ち往生",
    "gấu tấn công": "クマ 襲撃 出没",
    "gấu": "クマ 出没 被害",
    "hươu": "奈良の鹿 蹴る 迷惑",
    "bắt nạt": "いじめ 学校 問題",
    "học sinh": "高校生 学生",
    "giáo viên": "教師 不祥事",
    "du học sinh": "留学生 日本",
    "người việt": "ベトナム人 日本",
    "nhà hàng": "飲食店",
    "quán ăn": "飲食店",
    "ramen": "ラーメン",
    "sushi": "寿司",
    "izakaya": "居酒屋",
    "rác thải": "ゴミ屋敷 ポイ捨て",
    "thuế": "増税 税金 怒り",
    "biểu tình": "デモ 抗議 日本",
    "bầu cử": "選挙 政権",
    "bê bối": "スキャンダル 不祥事 謝罪",
    "xin lỗi": "謝罪会見 炎上",
    "cúi đầu": "謝罪会見",
    "robot": "ロボット 人手不足",
    "trí tuệ nhân tạo": "AI 日本",
    "mạng xã hội": "SNS 炎上 拡散",
    "viral": "拡散 炎上 バズ",
}

# Raw, shocking, eyewitness-focused Japan News & Dramatic B-Roll bank
JP_CONCEPT_BANK: list[dict[str, Any]] = [
    {
        "triggers": ["gạo", "giá gạo", "thiếu gạo", "vật giá", "tăng giá", "lạm phát", "siêu thị", "đắt đỏ", "chi tiêu", "yên", "円安", "物価高", "値上げ", "コメ", "米騒動"],
        "theme": "Bão giá, Thiếu gạo & Cơn sốc vật giá Nhật",
        "direct_ja": "物価高 値上げ 悲鳴 スーパー 実態 ニュース",
        "shock_ja": "令和の米騒動 コメ高騰 棚が空 怒り ニュース",
        "direct_en": "Japan rice shortage inflation crisis news",
        "substitutes": [
            ("スーパー 値上げ 棚が空 客の悲鳴 ニュース 映像", "Cảnh thật kệ hàng siêu thị Nhật trống trơn / bảng giá tăng sốc kèm phản ứng bức xúc của người dân"),
            ("半額シール 争奪戦 スーパー 節約 生活苦 ニュース", "Cảnh thực tế người Nhật chờ dán tem giảm giá nửa đêm/chiều tối — đánh mạnh vào cảm giác thắt chặt chi tiêu"),
            ("円安 急落 為替 衝撃 ニュース 日本経済", "Cảnh bảng tỷ giá đồng Yên lao dốc kèm không khí khẩn trương trên bản tin kinh tế Nhật"),
        ],
    },
    {
        "triggers": ["du lịch", "du khách", "quá tải", "khách nước ngoài", "inbound", "overtourism", "kyoto", "phú sĩ", "gion", "chặn", "hàng rào", "インバウンド", "オーバーツーリズム", "観光客", "迷惑"],
        "theme": "Cơn ác mộng Quá tải du lịch & Khách gây rối tại Nhật",
        "direct_ja": "オーバーツーリズム 迷惑 外国人観光客 怒り ニュース",
        "shock_ja": "外国人観光客 迷惑行為 マナー違反 激撮 現場 日本",
        "direct_en": "Japan overtourism bad tourists chaos news",
        "substitutes": [
            ("京都 市バス 乗れない 大混雑 住民の怒り ニュース", "Cảnh thật người dân Kyoto không chen nổi lên xe buýt, bức xúc trước đám đông du khách quá tải"),
            ("富士山 撮影スポット 危険横断 迷惑 外国人 激撮", "Cảnh quay thực tế du khách băng qua đường nguy hiểm/trèo rào chụp ảnh núi Phú Sĩ gây phẫn nộ"),
            ("外国人観光客 トラブル 注意 喧嘩 渋谷 京都 現場", "Clip thật xung đột/nhắc nhở du khách thiếu ý thức trên đường phố Nhật — tăng độ thật & kịch tính"),
        ],
    },
    {
        "triggers": ["cảnh sát", "bắt giữ", "tội phạm", "trộm", "cướp", "lừa đảo", "vụ án", "bạo lực", "đâm", "án mạng", "phá hoại", "vi phạm", "luật mới", "phạt", "逮捕", "事件", "警察", "強盗", "詐欺", "防犯カメラ"],
        "theme": "Tội phạm, Bắt giữ & Camera hiện trường tại Nhật",
        "direct_ja": "逮捕 瞬間 防犯カメラ 事件 現場 ニュース 日本",
        "shock_ja": "現行犯逮捕 逃走 追跡 現場 衝撃映像 日本 警察",
        "direct_en": "Japan crime arrest CCTV police chase news",
        "substitutes": [
            ("防犯カメラ 捉えた 犯行 瞬間 衝撃 ニュース 日本", "Cảnh trích xuất camera an ninh thật (CCTV) ghi lại khoảnh khắc phạm tội/đột nhập tại Nhật"),
            ("警察 パトカー 急行 現場 規制線 緊迫 ニュース", "Cảnh hiện trường giăng dây phong tỏa (規制線) và xe cảnh sát Nhật hú còi khẩn cấp — cực thật cho tin vụ án"),
            ("歌舞伎町 トラブル 警察 出動 現場 騒然", "Cảnh hỗn loạn có cảnh sát Nhật can thiệp tại hiện trường thực tế"),
        ],
    },
    {
        "triggers": ["tai nạn", "giao thông", "đâm xe", "xe đạp", "tàu điện", "shinkansen", "đi ngược chiều", "tài xế", "nghe điện thoại", "bằng lái", "交通", "事故", "ドラレコ", "逆走", "自転車", "違反"],
        "theme": "Tai nạn, Camera hành trình & Siết luật giao thông Nhật",
        "direct_ja": "ドラレコ 事故 瞬間 危険運転 ニュース 日本",
        "shock_ja": "衝撃 ドラレコ 逆走 暴走 衝突 瞬間 日本",
        "direct_en": "Japan dashcam crash traffic crackdown news",
        "substitutes": [
            ("ドラレコ 衝撃 瞬間 危険運転 煽り運転 日本", "Clip camera hành trình (Dashcam) thật tại Nhật ghi lại tình huống suýt va chạm/vi phạm cực sốc"),
            ("自転車 悪質 違反 警察 取り締まり 現場 ニュース", "Cảnh cảnh sát Nhật bắt phạt trực tiếp người đi xe đạp vi phạm (nghe điện thoại/vượt đèn đỏ) ngoài hiện trường"),
            ("満員電車 押し込み 大混乱 遅延 現場 東京", "Cảnh nhà ga Tokyo hỗn loạn vì sự cố tàu điện hoặc chen chúc nghẹt thở giờ cao điểm"),
        ],
    },
    {
        "triggers": ["động đất", "sóng thần", "bão", "lũ lụt", "sạt lở", "cháy", "thiên tai", "nắng nóng", "sốc nhiệt", "tuyết", "地震", "津波", "台風", "火災", "土砂崩れ", "冠水", "猛暑"],
        "theme": "Thiên tai, Cháy nổ & Khoảnh khắc kinh hoàng tại Nhật",
        "direct_ja": "衝撃 瞬間 地震 災害 被害 現場 ニュース 日本",
        "shock_ja": "緊急 災害 揺れ 冠水 火災 現場 撮影 日本",
        "direct_en": "Japan earthquake disaster caught on camera news",
        "substitutes": [
            ("地震 瞬間 激しい揺れ ドラレコ 防犯カメラ 日本", "Clip thật khoảnh khắc rung lắc dữ dội / đồ đạc đổ vỡ từ camera tại Nhật"),
            ("大雨 冠水 道路 川のように 現場 映像 日本", "Cảnh đường phố Nhật ngập sâu/nước chảy xiết quay trực tiếp từ điện thoại người dân"),
            ("火災 現場 黒煙 炎上 消防車 騒然 日本", "Cảnh hiện trường hỏa hoạn bốc khói đen và xe cứu hỏa Nhật khẩn cấp"),
        ],
    },
    {
        "triggers": ["lao động", "thiếu nhân lực", "thực tập sinh", "tokutei", "lương", "tăng ca", "làm thêm giờ", "công ty đen", "sa thải", "phá sản", "đóng cửa", "nợ lương", "bỏ trốn", "人手不足", "残業", "ブラック企業", "倒産", "過労"],
        "theme": "Khủng hoảng Lao động, Công ty đen & Phá sản tại Nhật",
        "direct_ja": "人手不足 倒産 ブラック企業 実態 ニュース 日本",
        "shock_ja": "限界 過労 賃金未払い 閉店ラッシュ 実態 日本",
        "direct_en": "Japan labor crisis karoshi bankruptcies news",
        "substitutes": [
            ("人手不足 閉店 廃業 悲鳴 現場 ニュース 日本", "Phóng sự thực tế chủ quán/doanh nghiệp Nhật kiệt quệ phải đóng cửa vì không tuyển nổi người"),
            ("東京 終電 疲れ果てた サラリーマン 路上で寝る 現実", "Cảnh thật nhân viên Nhật kiệt sức ngủ gục trên tàu chuyến cuối / vỉa hè Tokyo — phản ánh áp lực công sở cực mạnh"),
            ("技能実習生 外国人労働者 現場 トラブル 実態 ニュース", "Phóng sự hiện trường về lao động nước ngoài / thực tập sinh tại nhà máy, nông trại Nhật"),
        ],
    },
    {
        "triggers": ["dân số", "già hóa", "người già", "tỷ lệ sinh", "cô đơn", "chết cô độc", "nhà bỏ hoang", "akiya", "hikikomori", "少子化", "高齢化", "孤独死", "空き家", "引きこもり"],
        "theme": "Khủng hoảng Dân số, Chết cô độc & Làng ma Nhật Bản",
        "direct_ja": "空き家 放置 孤独死 限界集落 実態 ニュース 日本",
        "shock_ja": "衝撃 ゴミ屋敷 空き家 崩壊 孤独死 現場 日本",
        "direct_en": "Japan ghost town akiya kodokushi demographic crisis",
        "substitutes": [
            ("崩壊寸前 放置 空き家 近隣住民 怒り ニュース 日本", "Cảnh thật nhà bỏ hoang (Akiya) đổ nát, cỏ mọc um tùm gây nguy hiểm khiến hàng xóm bức xúc"),
            ("孤独死 特殊清掃 現場 実態 ドキュメンタリー 日本", "Phóng sự thật về đội dọn dẹp hiện trường chết cô độc (Tokushu Seiso) — cực mạnh về cảm xúc xã hội Nhật"),
            ("シャッター商店街 誰もいない 限界集落 衝撃 日本", "Cảnh phố xá hoang vắng đóng cửa hàng loạt minh họa thực trạng suy giảm dân số Nhật"),
        ],
    },
    {
        "triggers": ["ẩm thực", "nhà hàng", "quán ăn", "konbini", "bẩn", "ngộ độc", "dị vật", "chuột", "liếm", "sushi", "ramen", "bê bối", "xin lỗi", "食中毒", "異物混入", "迷惑動画", "炎上", "謝罪"],
        "theme": "Bê bối Vệ sinh thực phẩm, Quấy phá quán ăn & Xin lỗi tại Nhật",
        "direct_ja": "飲食店 炎上 異物混入 食中毒 謝罪 ニュース 日本",
        "shock_ja": "衝撃 迷惑動画 飲食店 炎上 不衛生 実態 日本",
        "direct_en": "Japan restaurant scandal hygiene viral outrage news",
        "substitutes": [
            ("飲食店 迷惑動画 炎上 損害賠償 ニュース 日本", "Bản tin gốc về các vụ quấy phá tại quán sushi băng chuyền/nhà hàng Nhật gây phẫn nộ toàn quốc"),
            ("企業 謝罪会見 頭を下げる フラッシュ ニュース 日本", "Cảnh lãnh đạo công ty Nhật cúi đầu xin lỗi trước rừng ống kính máy ảnh — cực chuẩn cho mọi tin bê bối/phốt"),
            ("食中毒 営業停止 保健所 立ち入り ニュース 日本", "Cảnh quán ăn Nhật bị đình chỉ kinh doanh vì mất vệ sinh/ngộ độc thực phẩm"),
        ],
    },
    {
        "triggers": ["gấu", "gấu tấn công", "hươu", "động vật", "rác", "môi trường", "クマ", "熊", "襲撃", "出没", "鹿"],
        "theme": "Gấu tấn công khu dân cư & Sự cố động vật tại Nhật",
        "direct_ja": "クマ 襲撃 出没 瞬間 現場 ニュース 日本",
        "shock_ja": "衝撃 クマ 市街地 出現 パニック 防犯カメラ 日本",
        "direct_en": "Japan bear attack caught on camera news",
        "substitutes": [
            ("クマ 市街地 突進 ドラレコ 防犯カメラ 衝撃 日本", "Clip camera hành trình/CCTV thật ghi lại cảnh gấu lao ra đường phố hoặc tấn công ở khu dân cư Nhật"),
            ("奈良の鹿 迷惑行為 炎上 現場 ニュース", "Clip hiện trường vụ việc liên quan hươu Nara gây tranh cãi dữ dội tại Nhật"),
        ],
    },
    {
        "triggers": ["học sinh", "trường học", "bắt nạt", "giáo viên", "đại học", "giáo dục", "いじめ", "学校", "教師", "不祥事"],
        "theme": "Bắt nạt học đường & Bê bối giáo dục tại Nhật",
        "direct_ja": "学校 いじめ 教師 不祥事 謝罪 ニュース 日本",
        "shock_ja": "衝撃 いじめ 動画 拡散 炎上 学校 謝罪 日本",
        "direct_en": "Japan school bullying teacher scandal news",
        "substitutes": [
            ("教育委員会 謝罪会見 いじめ 重大事態 ニュース 日本", "Cảnh Hội đồng Giáo dục/nhà trường Nhật cúi đầu họp báo xin lỗi về bê bối học đường"),
            ("日本 高校生 学校 校門 ニュース 現場", "Cảnh cổng trường học Nhật Bản phong cách phóng sự điều tra thời sự"),
        ],
    },
    {
        "triggers": ["chính trị", "thủ tướng", "thuế", "biểu tình", "bầu cử", "quốc hội", "bê bối", "政治", "増税", "デモ", "国会", "裏金", "怒り"],
        "theme": "Tranh cãi Chính trị, Tăng thuế & Phẫn nộ dư luận Nhật",
        "direct_ja": "増税 政治 怒り 国会 紛糾 ニュース 日本",
        "shock_ja": "大荒れ 国会 ヤジ デモ 抗議 現場 日本",
        "direct_en": "Japan politics tax outrage protest parliament news",
        "substitutes": [
            ("国会 大荒れ 怒号 追及 ニュース 映像 日本", "Cảnh nghị trường Quốc hội Nhật tranh cãi nảy lửa/chất vấn căng thẳng — kịch tính hơn nhiều so với cảnh tòa nhà tĩnh"),
            ("財務省 首相官邸前 抗議 デモ 増税 反対 現場", "Cảnh người dân Nhật biểu tình phản đối tăng thuế trước Bộ Tài chính / Phủ Thủ tướng"),
        ],
    },
    {
        "triggers": ["công nghệ", "ai", "robot", "mạng xã hội", "sns", "viral", "lừa đảo mạng", "deepfake", "ロボット", "AI", "SNS", "炎上"],
        "theme": "Làn sóng AI, Deepfake & Tranh cãi mạng xã hội Nhật",
        "direct_ja": "AI 悪用 SNS 炎上 詐欺 実態 ニュース 日本",
        "shock_ja": "衝撃 AI フェイク 詐欺 ロボット 現場 日本",
        "direct_en": "Japan AI controversy deepfake social media outrage news",
        "substitutes": [
            ("SNS 誹謗中傷 炎上 拡散 ニュース 解説 日本", "Phóng sự thật về làn sóng tẩy chay/bão mạng trên X & TikTok Nhật Bản"),
            ("日本 ロボット 人手不足 現場 導入 ニュース", "Cảnh robot thật đang vận hành trong nhà hàng/nhà máy Nhật Bản (không dùng CGI viễn tưởng)"),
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
    "đây", "vừa", "khiến", "rằng", "ngay", "hiện", "nay", "ngày", "càng", "nhưng",
    "tuy", "nhiên", "đặc", "biệt", "khu", "vực", "thời", "gian", "gần", "nhiều",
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


def _extract_jp_terms(scene_text: str) -> list[str]:
    """Extract specific Japanese terms ordered by appearance in the text (so main headline subject comes first)."""
    low = scene_text.lower()
    asc = _strip_accents(low)
    matches: list[tuple[int, int, str]] = []  # (pos, -key_len, jp_val)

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
    seen_tokens: set[str] = set()
    for _, _, val in matches:
        first_tok = val.split()[0]
        if first_tok not in seen_tokens:
            seen_tokens.add(first_tok)
            found.append(val)
        if len(found) >= 6:
            break
    return found


def _extract_core_keywords(scene_text: str, max_words: int = 5) -> str:
    if _has_japanese(scene_text):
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


def _dedupe_words(text: str, max_words: int = 5) -> str:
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


def _heuristic_analyze_scene(
    scene_index: int,
    scene_text: str,
    include_substitutes: bool,
    language_mode: LanguageMode,
    japan_only: bool = True,
    prefer_jp_news: bool = True,
    raw_shock_mode: bool = True,
) -> ScenePlan:
    lower_text = scene_text.lower()
    ascii_text = _strip_accents(lower_text)
    is_jp_input = _has_japanese(scene_text)

    jp_terms = _extract_jp_terms(scene_text)
    specific_terms = [t for t in jp_terms if t != "日本"]
    core_kw = _extract_core_keywords(scene_text, max_words=5)

    # Match Japan news & dramatic B-roll concepts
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
            )
        )

    # 1. HYPER-SPECIFIC DIRECT QUERIES (anchored to exact translated terms from THIS beat!)
    if is_jp_input:
        suffix = "衝撃 現場 ニュース" if raw_shock_mode else ("ニュース" if prefer_jp_news else "映像")
        add_q(
            direct_queries,
            f"{core_kw} {suffix}",
            "direct",
            "Tìm trực tiếp clip hiện trường & bản tin tiếng Nhật khớp sát nguyên văn đoạn tin",
            "ja",
        )

    if specific_terms:
        # Build a laser-specific Japanese query directly from the exact nouns/actions in the paragraph!
        exact_core = _dedupe_words(" ".join(specific_terms[:4]), max_words=4)
        mod = "衝撃 現場 ニュース" if raw_shock_mode else ("ニュース 映像" if prefer_jp_news else "実態")
        add_q(
            direct_queries,
            f"{exact_core} {mod}",
            "direct",
            f"Bám sát chính xác chi tiết đoạn tin ({exact_core}) — ưu tiên cảnh hiện trường & bản tin sốc",
            "ja",
        )

    if matched_concepts:
        top_c = matched_concepts[0][1]
        ent_prefix = " ".join(t.split()[0] for t in specific_terms[:2])
        if raw_shock_mode and top_c.get("shock_ja"):
            q_shock = f"{ent_prefix} {top_c['shock_ja']}".strip() if ent_prefix else top_c["shock_ja"]
            add_q(
                direct_queries,
                q_shock,
                "direct",
                f"Clip hiện trường thực tế / khoảnh khắc gây sốc sát chủ đề ({top_c['theme']})",
                "ja",
            )
        q_news = f"{ent_prefix} {top_c['direct_ja']}".strip() if ent_prefix else top_c["direct_ja"]
        add_q(
            direct_queries,
            q_news,
            "direct",
            f"Bản tin thời sự đài Nhật phân tích thực trạng ({top_c['theme']})",
            "ja",
        )
        if language_mode in ("ja_en", "both", "en") and len(direct_queries) < 3:
            add_q(
                direct_queries,
                top_c["direct_en"],
                "direct",
                f"Phóng sự quốc tế về sự việc tại Nhật ({top_c['theme']})",
                "en",
            )
    elif not direct_queries:
        add_q(
            direct_queries,
            f"日本 {core_kw} 衝撃 ニュース" if (japan_only and raw_shock_mode) else f"日本 {core_kw} ニュース",
            "direct",
            "Tìm clip thời sự & hiện trường liên quan trực tiếp đến đoạn tin",
            "ja" if japan_only else "vi",
        )

    if language_mode in ("ja_vi", "both", "vi") and not is_jp_input and len(direct_queries) < 3:
        vi_q = core_kw if ("nhật" in core_kw.lower() or not japan_only) else f"{core_kw} Nhật Bản"
        add_q(
            direct_queries,
            vi_q,
            "direct",
            "Tìm video tin tức tiếng Việt về vụ việc này để đối chiếu góc quay",
            "vi",
        )

    # 2. RAW / REAL / DRAMATIC SUBSTITUTE B-ROLL QUERIES (NO boring tourist vlogs!)
    if include_substitutes:
        for _, concept in matched_concepts[:2]:
            for sub_q, sub_reason in concept["substitutes"][:2]:
                add_q(substitute_queries, sub_q, "substitute", sub_reason, "ja")

        if specific_terms and len(substitute_queries) < 3:
            anchor = _dedupe_words(" ".join(specific_terms[:2]), max_words=2)
            add_q(
                substitute_queries,
                f"{anchor} 現場 騒然 ニュース 日本",
                "substitute",
                f"Cảnh hiện trường thực tế / đám đông xôn xao xoay quanh {anchor} tại Nhật (thay thế sát bối cảnh, không dùng vlog du lịch)",
                "ja",
            )

        if len(substitute_queries) < 2:
            add_q(
                substitute_queries,
                "日本 街の声 怒り 困惑 インタビュー ニュース",
                "substitute",
                "Clip phỏng vấn người dân Nhật phản ứng bức xúc/lo lắng ngoài đường phố — cắt xen cực thật cho bản tin",
                "ja",
            )
            add_q(
                substitute_queries,
                "東京 現場 緊急 ニュース 映像",
                "substitute",
                "B-roll không khí tin nóng/hiện trường tại Nhật thay thế cho đoạn dẫn chuyện căng thẳng",
                "ja",
            )

    visual_theme = (
        matched_concepts[0][1]["theme"]
        if matched_concepts
        else (f"Tin Nhật: {' · '.join(t.split()[0] for t in specific_terms[:3])}" if specific_terms else f"Đoạn tin Nhật {scene_index + 1}")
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
    raw_shock_mode: bool,
) -> str:
    lang_instr = {
        "ja": "Output ALL search queries in sharp, authentic Japanese (日本語) as used on Japanese breaking-news TV, X eyewitness clips, and viral Japanese TikTok.",
        "ja_en": "Output primary queries in sharp Japanese (日本語) for raw Japanese footage, plus at most 1 concise English query anchored to 'Japan' if truly useful.",
        "ja_vi": "Output primary queries in sharp Japanese (日本語), plus at most 1 concise Vietnamese query about Japan.",
        "both": "Prioritize natural Japanese (日本語) queries anchored to the exact incident.",
        "vi": "Prefer Vietnamese queries about Japan plus Japanese keywords.",
        "en": "Output concise English queries explicitly anchored to Japan.",
    }[language_mode]

    shock_instr = (
        "CRITICAL EDITORIAL STYLE — SHOCKING, RAW, REAL & LASER-FOCUSED:\n"
        "- The creator wants RAW, REAL, DRAMATIC, EYEWITNESS, ON-THE-GROUND footage (CCTV 防犯カメラ, dashcam ドラレコ, caught-on-camera 瞬間/激撮, public outrage 怒り/悲鳴/炎上, real chaos 大混乱/現場, shocking reality 実態/衝撃, press apology 謝罪会見, real street interviews 街の声).\n"
        "- NEVER generate boring 4K tourist walking tours, scenic drone shots, relaxing cityscapes, or generic stock aesthetics!\n"
        "- Stay LASER-CLOSE to the EXACT specific nouns, locations, prices, victims, perpetrators, and conflict in each paragraph."
        if raw_shock_mode
        else "Keep queries faithful to authentic Japanese TV news broadcasts and real-world Japanese locations."
    )

    jp_strict = (
        "PURE JAPAN CONSTRAINT: Every direct and substitute query MUST return footage filmed in JAPAN (日本語 news/TikTok/X). Never Western footage."
        if japan_only
        else ""
    )

    sub_instr = (
        "For EACH beat, generate 2-3 'substitute_queries' in Japanese (日本語): raw real-world Japanese parallel incidents, "
        "eyewitness street reactions (街の声 怒り), real CCTV/dashcam/scene footage, or tense Japanese news cutaways that fit the exact conflict/emotion of the beat. "
        "Provide a punchy Vietnamese 'reason' explaining why it makes the edit feel more real & dramatic."
        if include_substitutes
        else "Return [] for substitute_queries."
    )

    scenes_payload = [{"scene_index": i, "scene_text": s} for i, s in enumerate(scenes)]
    return f"""You are a viral Japanese news documentary producer & footage researcher (YouTube, TikTok, X).
Analyze each news paragraph and generate high-impact Japanese search queries that pull REAL, RAW, DRAMATIC, TOPIC-EXACT clips.

Rules:
- {shock_instr}
- {jp_strict}
- {lang_instr}
- Queries MUST be concise (3-5 Japanese keywords), concrete, and directly mirror the exact subject/conflict of each beat (no quotes, no boolean operators).
- For EACH beat, generate 2-3 'direct_queries' with a Vietnamese 'reason'.
- {sub_instr}
- Write 'visual_theme' in punchy Vietnamese (4-9 words).
- Return ONLY valid JSON matching:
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
    raw_shock_mode: bool = True,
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
        prompt = _build_ai_prompt(
            scenes_text, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
        )
        try:
            if settings.ai_provider == "gemini":
                parsed = await _call_gemini(prompt, settings)
                mode_label = f"AI Japan Raw/News ({settings.gemini_model or 'gemini-2.5-flash'})"
            else:
                parsed = await _call_openai_compat(prompt, settings)
                mode_label = f"AI Japan Raw/News ({settings.openai_model or 'openai-compat'})"

            ai_scenes = parsed.get("scenes", [])
            plans: list[ScenePlan] = []
            for idx, stext in enumerate(scenes_text):
                matched = next((s for s in ai_scenes if s.get("scene_index") == idx), None)
                if not matched and idx < len(ai_scenes):
                    matched = ai_scenes[idx]
                if not matched:
                    plans.append(
                        _heuristic_analyze_scene(
                            idx, stext, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
                        )
                    )
                    continue

                d_qs = [
                    QueryItem(
                        query=str(q.get("query", "")).strip(),
                        match_type="direct",
                        reason=str(q.get("reason", "Clip hiện trường & tin tức Nhật khớp sát đoạn tin")),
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
                            reason=str(q.get("reason", "Cảnh thật / phản ứng thực tế tại Nhật thay thế tương đương")),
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
            warnings.append(f"AI analyzer fallback sang Free Japan Raw/News ({type(exc).__name__}: {str(exc)[:100]})")

    plans = [
        _heuristic_analyze_scene(
            i, s, include_substitutes, language_mode, japan_only, prefer_jp_news, raw_shock_mode
        )
        for i, s in enumerate(scenes_text)
    ]
    label = "Free Japan Raw/Shock News (Zero-Key)" if raw_shock_mode else "Free Japan News (Zero-Key)"
    return plans, label, warnings
