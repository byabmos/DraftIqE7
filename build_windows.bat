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
    --name AbmosRTACoach --paths src ^
    --add-data "src\abmos_rta_coach\data\sample_heroes.json;abmos_rta_coach\data" ^
    --add-data "src\abmos_rta_coach\db\schema.sql;abmos_rta_coach\db" ^
    --add-data "src\abmos_rta_coach\db\schema_v2.sql;abmos_rta_coach\db" ^
    src\abmos_rta_coach\__main__.py || goto :failed

echo Built dist\AbmosRTACoach\AbmosRTACoach.exe
exit /b 0

:failed
echo Build failed.
exit /b 1
