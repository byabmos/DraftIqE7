@echo off
rem Collects hero data and pictures from the internet and installs them for this Windows user.
rem Add --pack DraftIqE7-hero-data.zip to also make a file for other PCs in the household.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Run build_windows.bat first.
    exit /b 1
)
set PYTHONPATH=src
.venv\Scripts\python.exe -m draftiqe7.ingest %*
exit /b %errorlevel%
