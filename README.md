# SourceScout 🇯🇵 — Japan News Multi-Platform Source & B-Roll Finder

Tool chuyên dụng cho **content tin tức thuần Nhật Bản**: dán 1 bài tin tức bạn viết vào, tool tự tách đoạn tin, chuyển ý/địa danh sang **từ khóa tiếng Nhật (`日本語`)**, quét **YouTube, TikTok và X** để trả về:
- **📺 Source trực tiếp (ưu tiên đài thời sự Nhật):** `ANNnewsCH`, `TBS NEWS DIG`, `FNNプライムオンライン`, `日テレNEWS`, `MBS NEWS`, `NHK`, TikTok & X Nhật.
- **🔄 Source B-Roll thuần Nhật thay thế tương đương:** Cảnh đường phố Tokyo/Kyoto, siêu thị Nhật, tàu điện JR, công sở, konbini, xe cảnh sát Nhật... không lẫn stock phương Tây.

## 1. Chạy ngay trên mọi máy Windows (Không cần cài Python)
Tải file **`SourceScout.exe`** từ mục **[Releases](https://github.com/duynguyendnhhb08/SourceScout/releases/latest)** và nhấp đúp để chạy.
- App tự mở trình duyệt tại `http://127.0.0.1:8765`.
- Cài đặt API Key và lịch sử được lưu bền vững tại `%APPDATA%\SourceScout`.

## 2. Tự động cập nhật (Auto-Update)
- Khi có bản **GitHub Release** mới đính kèm `SourceScout.exe`, app sẽ tự kiểm tra, tải về, xác thực `SHA256`, tự thay thế file `.exe` và khởi động lại phiên bản mới.
- Có thể bật/tắt tự động cập nhật khi khởi động hoặc bấm **Kiểm tra bản cập nhật ngay** trong mục **Settings / API**.

## 3. Tự build file `.exe` từ mã nguồn
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt pyinstaller
.\.venv\Scripts\python build_exe.py
```
File thực thi sẽ được tạo tại `dist\SourceScout.exe` kèm `dist\SourceScout.exe.sha256`.

## 4. Phát hành phiên bản mới (Tự động build qua GitHub Actions)
1. Cập nhật `APP_VERSION` trong `app/version.py` (ví dụ `"1.0.1"`).
2. Commit & đẩy tag mới:
```powershell
git add .
git commit -m "Release v1.0.1"
git tag v1.0.1
git push origin main --tags
```
GitHub Actions sẽ tự động build `SourceScout.exe` và đăng lên GitHub Releases — mọi máy đang chạy `SourceScout.exe` sẽ tự động nhận bản cập nhật!
