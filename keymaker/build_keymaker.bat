@echo off
rem Builds the owner's key maker on Windows 10/11 x64. Never give the result to anyone.
rem It has its own environment and output folders, so no app build can pick it up.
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
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name DraftIqE7KeyMaker --paths . --paths ..\src ^
    --icon ..\src\draftiqe7\assets\icon.ico ^
    --add-data "..\src\draftiqe7\assets\icon.png;draftiqe7\assets" ^
    draftiqe7_keymaker\__main__.py || goto :failed

echo Built keymaker\dist\DraftIqE7KeyMaker\DraftIqE7KeyMaker.exe
echo Keep it on your own PC only.
exit /b 0

:failed
echo Build failed.
exit /b 1
