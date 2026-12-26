@echo off
rem Makes the ZIP for the testers from the finished installer. Run build_windows.bat and
rem build_installer.bat first. docs\tester.md says what to do with it.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe goto :not_built
if not exist dist\DraftIqE7\DraftIqE7.exe goto :not_built
.venv\Scripts\python.exe tools\check_package.py dist\DraftIqE7 || goto :failed
.venv\Scripts\python.exe tools\make_tester.py || goto :failed

echo The ZIP is in dist\tester
dir /b dist\tester
exit /b 0

:not_built
echo The program is not built yet. Run build_windows.bat, then build_installer.bat.

:failed
echo The ZIP for the testers was not made.
exit /b 1
