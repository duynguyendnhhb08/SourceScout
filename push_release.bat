@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%LOCALAPPDATA%\Programs\Git\cmd;%PATH%"

echo ========================================================
echo   Push SourceScout v1.0.0 len GitHub & Tao Release tu dong
echo   Repo: https://github.com/duynguyendnhhb08/SourceScout
echo ========================================================
echo.
echo [1/2] Dang push nhanh main va tag v1.0.0...
echo (Neu cua so dang nhap GitHub hien len, hay chon "Sign in with your browser")
echo.
git push -u origin main --tags
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [LOI] Push that bai. Hay kiem tra quyen truy cap repo GitHub cua ban.
    pause
    exit /b 1
)

echo.
echo [2/2] Push thanh cong!
echo GitHub Actions dang tu dong build SourceScout.exe va phat hanh Release v1.0.0.
echo Ban co the theo doi tien trinh tai:
echo   https://github.com/duynguyendnhhb08/SourceScout/actions
echo   https://github.com/duynguyendnhhb08/SourceScout/releases
start "" "https://github.com/duynguyendnhhb08/SourceScout/actions"
echo.
pause
