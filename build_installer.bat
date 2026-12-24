@echo off
rem Makes the installer from the program in dist\DraftIqE7. Run build_windows.bat first.
rem Needs Inno Setup 6.3 or newer, which this script never downloads.
rem     build_installer.bat
rem     build_installer.bat "D:\Tools\Inno Setup 6"     if Inno Setup is somewhere else
setlocal
cd /d "%~dp0"

set "ISCC="
if "%~1"=="" goto :search
if exist "%~1\ISCC.exe" set "ISCC=%~1\ISCC.exe"
if not defined ISCC echo There is no ISCC.exe in "%~1".
if not defined ISCC goto :failed
goto :found

:search
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC for %%I in (ISCC.exe) do set "ISCC=%%~$PATH:I"
if defined ISCC goto :found
echo Inno Setup is missing. Install Inno Setup 6.3 or newer from jrsoftware.org (it can be
echo installed for you alone, without administrator rights), or give its folder:
echo     build_installer.bat "D:\Tools\Inno Setup 6"
goto :failed

:found
if not exist .venv\Scripts\python.exe goto :not_built
if not exist dist\DraftIqE7\DraftIqE7.exe goto :not_built
.venv\Scripts\python.exe installer\version.py build\release || goto :failed
.venv\Scripts\python.exe tools\check_package.py dist\DraftIqE7 || goto :failed
"%ISCC%" installer\draftiqe7.iss || goto :failed

echo The installer is in dist\installer
dir /b dist\installer
exit /b 0

:not_built
echo The program is not built yet. Run build_windows.bat first.

:failed
echo The installer was not made.
exit /b 1
