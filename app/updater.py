from __future__ import annotations

import asyncio
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from .paths import get_exe_path, is_frozen
from .version import APP_NAME, APP_VERSION, EXE_ASSET_NAME, GITHUB_REPO

UPDATE_STATE: dict[str, Any] = {
    "status": "idle",  # idle | checking | downloading | verifying | applying | error
    "progress_pct": 0,
    "message": "",
    "target_version": "",
}


def parse_version(tag: str) -> tuple[int, ...]:
    cleaned = re.sub(r"^[^0-9]*", "", (tag or "").strip())
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    lv = parse_version(latest)
    cv = parse_version(current)
    max_len = max(len(lv), len(cv))
    lv = lv + (0,) * (max_len - len(lv))
    cv = cv + (0,) * (max_len - len(cv))
    return lv > cv


async def check_for_update(timeout: float = 8.0) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{APP_NAME}/{APP_VERSION}",
    }
    base = {
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "is_frozen": is_frozen(),
        "github_repo": GITHUB_REPO,
        "release_url": f"https://github.com/{GITHUB_REPO}/releases",
        "download_url": None,
        "sha256_url": None,
        "asset_name": None,
        "asset_size": None,
        "release_notes": "",
        "published_at": None,
        "error": None,
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 404:
                base["error"] = "Chưa có bản Release nào trên GitHub."
                return base
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        base["error"] = f"Không thể kiểm tra cập nhật: {type(exc).__name__}"
        return base

    tag = str(data.get("tag_name") or "").strip()
    latest = tag.lstrip("vV") or APP_VERSION
    assets = data.get("assets") or []

    exe_asset = None
    sha_asset = None
    for a in assets:
        name = str(a.get("name") or "")
        if name.lower() == EXE_ASSET_NAME.lower():
            exe_asset = a
        elif name.lower().endswith(".exe") and exe_asset is None:
            exe_asset = a
        elif name.lower().endswith(".sha256"):
            sha_asset = a

    base["latest_version"] = latest
    base["update_available"] = is_newer_version(latest, APP_VERSION)
    base["release_url"] = data.get("html_url") or base["release_url"]
    base["release_notes"] = (data.get("body") or "")[:1200]
    base["published_at"] = data.get("published_at")
    if exe_asset:
        base["download_url"] = exe_asset.get("browser_download_url")
        base["asset_name"] = exe_asset.get("name")
        base["asset_size"] = exe_asset.get("size")
    if sha_asset:
        base["sha256_url"] = sha_asset.get("browser_download_url")
    return base


async def _fetch_expected_sha256(sha256_url: str | None) -> str | None:
    if not sha256_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            r = await client.get(sha256_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
            if r.status_code == 200:
                m = re.search(r"\b([a-fA-F0-9]{64})\b", r.text)
                if m:
                    return m.group(1).lower()
    except Exception:
        return None
    return None


def _spawn_windows_replacer(
    current_exe: Path,
    new_exe: Path,
    pid: int,
    relaunch_port: int | None = None,
    reopen_browser: bool = False,
) -> None:
    """Create and launch a detached helper script that waits for exit, swaps .exe, and relaunches."""
    upd_dir = new_exe.parent
    bat_path = upd_dir / "apply_update.bat"
    backup_exe = current_exe.with_suffix(".exe.bak")

    extra_args = ["--updated"]
    if not reopen_browser:
        extra_args.append("--no-browser")
    if relaunch_port:
        extra_args.extend(["--port", str(relaunch_port)])
    args_str = " ".join(extra_args)

    bat_content = f"""@echo off
chcp 65001 >nul
echo [SourceScout Auto-Update] Dang cap nhat phien ban moi...
:waitloop
tasklist /FI "PID eq {pid}" 2>nul | find /I "{pid}" >nul
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >nul
    goto waitloop
)
timeout /t 1 /nobreak >nul

set RETRIES=0
:swaploop
if exist "{backup_exe}" del /f /q "{backup_exe}" >nul 2>&1
move /y "{current_exe}" "{backup_exe}" >nul 2>&1
move /y "{new_exe}" "{current_exe}" >nul 2>&1
if exist "{current_exe}" goto launch
set /a RETRIES+=1
if %RETRIES% LSS 10 (
    timeout /t 1 /nobreak >nul
    goto swaploop
)
if exist "{backup_exe}" move /y "{backup_exe}" "{current_exe}" >nul 2>&1
echo [SourceScout Auto-Update] Cap nhat that bai, da khoi phuc ban cu.
pause
exit /b 1

:launch
if exist "{backup_exe}" del /f /q "{backup_exe}" >nul 2>&1
start "" "{current_exe}" {args_str}
del /f /q "%~f0" >nul 2>&1
"""
    bat_path.write_text(bat_content, encoding="utf-8")

    creation_flags = 0
    if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        creation_flags |= subprocess.CREATE_NEW_PROCESS_GROUP
    if hasattr(subprocess, "DETACHED_PROCESS"):
        creation_flags |= subprocess.DETACHED_PROCESS

    subprocess.Popen(
        ["cmd.exe", "/c", str(bat_path)],
        close_fds=True,
        creationflags=creation_flags,
    )


async def download_and_apply_update(
    download_url: str,
    latest_version: str,
    sha256_url: str | None = None,
    exit_delay_sec: float = 1.0,
    reopen_browser: bool = False,
) -> dict[str, Any]:
    """Download new SourceScout.exe, verify integrity, spawn self-replacer, and exit current process."""
    current_exe = get_exe_path()
    if current_exe is None:
        return {
            "ok": False,
            "message": "Đang chạy ở chế độ mã nguồn Python (dev). Hãy chạy SourceScout.exe để dùng tự động cập nhật, hoặc chạy git pull.",
        }

    UPDATE_STATE.update(
        {
            "status": "downloading",
            "progress_pct": 1,
            "message": f"Đang tải phiên bản v{latest_version}...",
            "target_version": latest_version,
        }
    )

    upd_dir = Path(tempfile.gettempdir()) / "SourceScout_update"
    upd_dir.mkdir(parents=True, exist_ok=True)
    new_exe = upd_dir / "SourceScout_new.exe"

    try:
        expected_sha = await _fetch_expected_sha256(sha256_url)
        hasher = hashlib.sha256()

        async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
            async with client.stream(
                "GET",
                download_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            ) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length") or 0)
                downloaded = 0
                with open(new_exe, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=131072):
                        if not chunk:
                            continue
                        f.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(98, int(downloaded * 100 / total))
                            UPDATE_STATE["progress_pct"] = pct
                            UPDATE_STATE["message"] = (
                                f"Đang tải v{latest_version}: {downloaded / 1048576:.1f} / {total / 1048576:.1f} MB ({pct}%)"
                            )

        UPDATE_STATE["status"] = "verifying"
        UPDATE_STATE["progress_pct"] = 99
        UPDATE_STATE["message"] = "Đang xác thực file thực thi..."

        with open(new_exe, "rb") as f:
            magic = f.read(2)
        if magic != b"MZ" or new_exe.stat().st_size < 1_000_000:
            raise ValueError("File tải về không phải file .exe hợp lệ.")

        if expected_sha and hasher.hexdigest().lower() != expected_sha:
            raise ValueError("Mã SHA256 không khớp — hủy cập nhật để đảm bảo an toàn.")

        UPDATE_STATE["status"] = "applying"
        UPDATE_STATE["progress_pct"] = 100
        UPDATE_STATE["message"] = f"Đang cài đặt v{latest_version} và khởi động lại..."

        active_port_env = os.environ.get("SOURCESCOUT_ACTIVE_PORT", "")
        relaunch_port = int(active_port_env) if active_port_env.isdigit() else None
        _spawn_windows_replacer(
            current_exe,
            new_exe,
            os.getpid(),
            relaunch_port=relaunch_port,
            reopen_browser=reopen_browser,
        )

        async def _exit_soon() -> None:
            await asyncio.sleep(exit_delay_sec)
            os._exit(0)

        asyncio.create_task(_exit_soon())
        return {
            "ok": True,
            "message": f"Đã tải xong v{latest_version}. Ứng dụng đang tự động cập nhật và khởi động lại...",
        }
    except Exception as exc:
        if new_exe.exists():
            try:
                new_exe.unlink()
            except Exception:
                pass
        UPDATE_STATE.update(
            {
                "status": "error",
                "progress_pct": 0,
                "message": f"Lỗi cập nhật: {exc}",
            }
        )
        return {"ok": False, "message": f"Lỗi khi tải bản cập nhật: {exc}"}
