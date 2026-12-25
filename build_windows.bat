@echo off
rem Builds the app on Windows 10/11 x64. ROADMAP.md says what has been checked there.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe goto :failed
.venv\Scripts\python.exe -c "import sys; sys.exit(sys.version_info < (3, 11))" || (
    echo Python 3.11 or newer is required.
    goto :failed
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto :failed
.venv\Scripts\python.exe -m pytest || goto :failed
.venv\Scripts\python.exe installer\version.py build\release || goto :failed
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name DraftIqE7 --paths src ^
    --version-file build\release\version_info.txt ^
    --icon src\draftiqe7\assets\icon.ico ^
    --add-data "src\draftiqe7\assets\icon.ico;draftiqe7\assets" ^
    --add-data "src\draftiqe7\assets\icon.png;draftiqe7\assets" ^
    --add-data "src\draftiqe7\assets\logo.svg;draftiqe7\assets" ^
    --add-data "src\draftiqe7\draft\draft_rules.json;draftiqe7\draft" ^
    --add-data "src\draftiqe7\knowledge\entries.json;draftiqe7\knowledge" ^
    --add-data "src\draftiqe7\knowledge\nicknames.json;draftiqe7\knowledge" ^
    --add-data "src\draftiqe7\knowledge\openings.json;draftiqe7\knowledge" ^
    --add-data "src\draftiqe7\access\public_keys.json;draftiqe7\access" ^
    --add-data "src\draftiqe7\access\revoked_keys.json;draftiqe7\access" ^
    --add-data "src\draftiqe7\db\schema.sql;draftiqe7\db" ^
    --add-data "src\draftiqe7\db\schema_v2.sql;draftiqe7\db" ^
    --add-data "src\draftiqe7\db\schema_v3.sql;draftiqe7\db" ^
    --add-data "src\draftiqe7\db\schema_v4.sql;draftiqe7\db" ^
    --add-data "src\draftiqe7\db\schema_v5.sql;draftiqe7\db" ^
    src\draftiqe7\__main__.py || goto :failed

rem Leave out the parts of Qt the app does not use, prove that every screen still works
rem without them, and stop if the folder holds anything that must not be passed on.
.venv\Scripts\python.exe installer\prune.py dist\DraftIqE7 || goto :failed
del build\release\self_check.txt 2>nul
start /wait "" dist\DraftIqE7\DraftIqE7.exe --self-check build\release\self_check.txt
set "CHECKED=%errorlevel%"
if exist build\release\self_check.txt type build\release\self_check.txt
if not "%CHECKED%"=="0" goto :failed
.venv\Scripts\python.exe tools\check_package.py dist\DraftIqE7 || goto :failed

echo Built dist\DraftIqE7\DraftIqE7.exe
exit /b 0

:failed
echo Build failed.
exit /b 1
