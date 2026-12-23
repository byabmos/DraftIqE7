@echo off
rem Builds the app on Windows 10/11 x64. Not yet validated on Windows (milestone M3).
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
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name DraftIqE7 --paths src ^
    --icon src\draftiqe7\assets\icon.ico ^
    --add-data "src\draftiqe7\assets\icon.ico;draftiqe7\assets" ^
    --add-data "src\draftiqe7\assets\icon.png;draftiqe7\assets" ^
    --add-data "src\draftiqe7\assets\logo.svg;draftiqe7\assets" ^
    --add-data "src\draftiqe7\data\sample_heroes.json;draftiqe7\data" ^
    --add-data "src\draftiqe7\db\schema.sql;draftiqe7\db" ^
    --add-data "src\draftiqe7\db\schema_v2.sql;draftiqe7\db" ^
    src\draftiqe7\__main__.py || goto :failed

echo Built dist\DraftIqE7\DraftIqE7.exe
exit /b 0

:failed
echo Build failed.
exit /b 1
