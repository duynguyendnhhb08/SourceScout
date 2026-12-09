@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%LOCALAPPDATA%\Programs\Git\cmd;%PATH%"

set /p NEWVER=Nhap phien ban moi (vi du 1.0.1): 
if "%NEWVER%"=="" exit /b 1

echo Dang cap nhat APP_VERSION = "%NEWVER%" trong app\version.py...
powershell -NoProfile -Command "(Get-Content 'app\version.py') -replace 'APP_VERSION = \".*\"', 'APP_VERSION = \"%NEWVER%\"' | Set-Content 'app\version.py' -Encoding UTF8"

git add -A
git commit -m "Release v%NEWVER%"
git tag -f "v%NEWVER%"
git push origin main --tags

echo.
echo Da day tag v%NEWVER%! GitHub Actions se tu build & publish Release v%NEWVER%.
echo Tat ca cac may dang chay SourceScout.exe se tu dong cap nhat khi mo app!
start "" "https://github.com/duynguyendnhhb08/SourceScout/actions"
pause
