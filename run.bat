@echo off
setlocal
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
    py -3 -m web_studio --open %*
    if errorlevel 1 pause
    exit /b
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
    python -m web_studio --open %*
    if errorlevel 1 pause
    exit /b
)
echo Python 3.11 atau lebih baru tidak ditemukan. Baca START_HERE.md.
pause
exit /b 1
