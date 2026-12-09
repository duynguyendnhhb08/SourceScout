from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from app.main import app
from app.paths import get_data_dir, is_frozen
from app.storage import load_settings
from app.updater import check_for_update, download_and_apply_update
from app.version import APP_NAME, APP_VERSION, GITHUB_REPO


def _configure_console_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _get_cli_port() -> int:
    for idx, arg in enumerate(sys.argv):
        if arg == "--port" and idx + 1 < len(sys.argv) and sys.argv[idx + 1].isdigit():
            return int(sys.argv[idx + 1])
    env_p = os.environ.get("SOURCESCOUT_PORT", "")
    return int(env_p) if env_p.isdigit() else 0


def _is_sourcescout_running(port: int) -> bool:
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=0.9)
        if r.status_code == 200:
            data = r.json()
            return data.get("status") == "ok" and "github_repo" in data
    except Exception:
        pass
    return False


def _find_free_port(start: int = 8765, end: int = 8799) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def _open_browser_when_ready(url: str, port: int) -> None:
    for _ in range(40):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.25)


async def _run_startup_auto_update() -> bool:
    """Return True if an update was triggered and this process is exiting."""
    settings = load_settings()
    if not is_frozen() or not settings.auto_update:
        return False
    if "--updated" in sys.argv or "--no-auto-update" in sys.argv:
        return False

    print(f"[Auto-Update] Đang kiểm tra bản mới từ github.com/{GITHUB_REPO}...", flush=True)
    info = await check_for_update(timeout=5.0)
    if not info.get("update_available") or not info.get("download_url"):
        return False

    latest = info["latest_version"]
    print(f"[Auto-Update] Phát hiện bản mới v{latest} (hiện tại v{APP_VERSION})! Đang tự động tải & cài đặt...", flush=True)
    res = await download_and_apply_update(
        download_url=info["download_url"],
        latest_version=latest,
        sha256_url=info.get("sha256_url"),
        exit_delay_sec=0.4,
        reopen_browser=True,
    )
    print(f"[Auto-Update] {res.get('message', '')}", flush=True)
    if res.get("ok"):
        await asyncio.sleep(1.5)
        return True
    return False


def main() -> None:
    _configure_console_utf8()
    print("=" * 58, flush=True)
    print(f"  {APP_NAME} v{APP_VERSION} — Japan News Multi-Platform Source Finder", flush=True)
    print(f"  Repo: https://github.com/{GITHUB_REPO}", flush=True)
    print(f"  Data: {get_data_dir()}", flush=True)
    print("=" * 58, flush=True)

    requested_port = _get_cli_port()

    # Single-instance check: if SourceScout is already running on 8765, just open it instead of spawning 8766!
    if requested_port == 0 and "--updated" not in sys.argv and _is_sourcescout_running(8765):
        url = "http://127.0.0.1:8765"
        print(f"\n  SourceScout đang chạy sẵn tại: {url} -> Đang mở trình duyệt...", flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        return

    # Check & auto-update before starting server (only in frozen .exe mode)
    try:
        updating = asyncio.run(_run_startup_auto_update())
        if updating:
            return
    except Exception as exc:
        print(f"[Auto-Update] Bỏ qua kiểm tra khi khởi động ({type(exc).__name__})", flush=True)

    port = requested_port or _find_free_port(8765, 8799)
    os.environ["SOURCESCOUT_ACTIVE_PORT"] = str(port)
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Server đang chạy tại: {url}", flush=True)
    print("  (Giữ cửa sổ này mở khi đang dùng app — đóng cửa sổ để thoát)\n", flush=True)

    if "--no-browser" not in sys.argv:
        threading.Thread(target=_open_browser_when_ready, args=(url, port), daemon=True).start()

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )


if __name__ == "__main__":
    main()
