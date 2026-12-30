@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "ROOT=%~dp0"
set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" goto missing
if not exist "%ROOT%Source\packaging\offline\Offline.cs" goto missing
if not exist "%ROOT%Dependencies\runtime_win64.zip" goto missing
set "TMPBUILD=%ROOT%FVS-Boot-%RANDOM%-%RANDOM%-%RANDOM%"
mkdir "%TMPBUILD%" || goto failed
"%CSC%" /nologo /target:exe /warnaserror+ /platform:x64 /optimize+ /codepage:65001 /reference:System.Windows.Forms.dll /reference:System.IO.Compression.dll /out:"%TMPBUILD%\Offline.exe" "%ROOT%Source\packaging\windows\Common.cs" "%ROOT%Source\packaging\offline\Offline.cs"
if errorlevel 1 goto failed
if not "%~1"=="" goto named
"%TMPBUILD%\Offline.exe"
goto done
:named
if /I "%~1"=="--prepare" goto prepare
if /I not "%~1"=="--setup" goto failed
"%TMPBUILD%\Offline.exe" --setup "%~2" "%~3"
goto done
:prepare
"%TMPBUILD%\Offline.exe" --prepare
:done
set "RC=%errorlevel%"
if exist "%TMPBUILD%\Offline.exe" del /q "%TMPBUILD%\Offline.exe"
rmdir "%TMPBUILD%" 2>nul
if not "%RC%"=="0" if "%~1"=="" pause
exit /b %RC%
:missing
echo Extract the full x64 offline kit with Source and Dependencies. .NET Framework 4.7.2+ is required.
:failed
echo The offline build did not finish. Existing installations were left alone.
if "%~1"=="" pause
exit /b 1
