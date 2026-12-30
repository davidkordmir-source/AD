@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Compatibility entry for existing offline scripts. The interactive entry is Build.exe.
set "KIT=%~dp0..\..\.."
if not exist "%KIT%\Build.exe" exit /b 2
if "%~1"=="" goto start
if /I "%~1"=="--prepare" goto check
if /I not "%~1"=="--setup" exit /b 2
"%KIT%\Build.exe" --setup "%~2" "%~3"
exit /b %ERRORLEVEL%
:check
"%KIT%\Build.exe" --prepare
exit /b %ERRORLEVEL%
:start
"%KIT%\Build.exe"
exit /b %ERRORLEVEL%
