@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
call "%~dp0_Activate_Offline.bat"
if errorlevel 1 exit /b 1
"%SV_RUNTIME%\python.exe" -B "%~dp0verify_package.py"
exit /b %errorlevel%
