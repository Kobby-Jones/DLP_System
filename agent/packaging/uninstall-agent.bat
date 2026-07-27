@echo off
REM Remove the DLP Endpoint Agent service. Run as Administrator.
setlocal
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
    echo ERROR: Run this file as administrator.
    pause
    exit /b 1
)

echo Stopping service...
"%~dp0dlp-agent.exe" stop 2>nul
echo Removing service...
"%~dp0dlp-agent.exe" remove
echo.
echo DLP Endpoint Agent removed. Logs remain in C:\ProgramData\DLPAgent\.
pause
