@echo off
REM ---------------------------------------------------------------------------
REM Install the DLP Endpoint Agent as a Windows Service.
REM RIGHT-CLICK THIS FILE AND CHOOSE "RUN AS ADMINISTRATOR".
REM ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Administrator rights are required.
    echo Right-click install-agent.bat and choose "Run as administrator".
    echo.
    pause
    exit /b 1
)

if not exist "%~dp0dlp-agent.exe" (
    echo ERROR: dlp-agent.exe not found in this folder.
    pause
    exit /b 1
)

if not exist "%~dp0agent.ini" (
    echo ERROR: agent.ini not found. Copy agent.ini.template to agent.ini and edit it first.
    pause
    exit /b 1
)

findstr /C:"change_me" "%~dp0agent.ini" >nul
if not errorlevel 1 (
    echo.
    echo WARNING: agent.ini still contains the default enrollment secret ^(change_me^).
    echo Enrollment will fail unless this matches the server's AGENT_ENROLLMENT_SECRET.
    echo.
    choice /M "Continue anyway"
    if errorlevel 2 exit /b 1
)

echo Installing service...
"%~dp0dlp-agent.exe" --startup auto install
if errorlevel 1 goto :fail

echo Configuring automatic restart on failure...
sc failure DLPAgent reset= 86400 actions= restart/60000/restart/60000/restart/60000 >nul

echo Starting service...
"%~dp0dlp-agent.exe" start
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo  DLP Endpoint Agent installed and running.
echo.
echo  It starts automatically at boot, with no terminal window,
echo  and restarts by itself if it stops unexpectedly.
echo.
echo  Log file: C:\ProgramData\DLPAgent\agent.log
echo  Check status:  sc query DLPAgent
echo ============================================================
echo.
pause
goto :eof

:fail
echo.
echo INSTALL FAILED - see the error above.
echo Check C:\ProgramData\DLPAgent\agent.log for details.
pause
exit /b 1
