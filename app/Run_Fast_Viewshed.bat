@echo off
setlocal DisableDelayedExpansion
set "FAST_VIEWSHED_PROFILE=%APPDATA%\FastViewshedStudio\Current"
cd /d "%~dp0"
if not exist "%~dp0runtime_offline\.offline-ready.json" goto failed
if not exist "%~dp0RUNTIME_READY.json" goto failed
call "%~dp0_Activate_Offline.bat"
if errorlevel 1 goto failed
"%SV_RUNTIME%\pythonw.exe" -B -s "%~dp0FastViewshed_GUI.py"
if errorlevel 1 exit /b 10
exit /b 0
:failed
echo Startup failed. Repair the installation using the trusted Setup file.
if /i not "%~1"=="--launcher" pause
exit /b 1
