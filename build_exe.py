from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--console",
        "--name",
        "SourceScout",
        "--add-data",
        "static;static",
        "--collect-all",
        "ddgs",
        "--collect-all",
        "primp",
        "--collect-all",
        "certifi",
        "--collect-submodules",
        "yt_dlp",
        "--collect-submodules",
        "uvicorn",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "launcher.py",
    ]
    print("Running PyInstaller:", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)

    exe_path = ROOT / "dist" / "SourceScout.exe"
    if not exe_path.exists():
        raise SystemExit("Build failed: dist/SourceScout.exe not found!")

    sha = hashlib.sha256(exe_path.read_bytes()).hexdigest().lower()
    sha_file = ROOT / "dist" / "SourceScout.exe.sha256"
    sha_file.write_text(f"{sha}  SourceScout.exe\n", encoding="utf-8")
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"\nBUILD SUCCESS: {exe_path} ({size_mb:.2f} MB)")
    print(f"SHA256: {sha}")


if __name__ == "__main__":
    main()
