@echo off
REM ---------------------------------------------------------------------------
REM Build the DLP agent executables. Run on a Windows machine with Python 3.12+.
REM Produces dist\dlp-agent.exe and dist\dlp-agent-tray.exe
REM ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0\.."

echo [1/3] Installing build and runtime dependencies...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :fail
python -m pip install pyinstaller pywin32 pystray pillow || goto :fail

echo [2/3] Building executables...
python -m PyInstaller packaging\dlp-agent.spec --noconfirm --distpath dist --workpath build || goto :fail

echo [3/3] Staging deployment files...
if not exist dist\agent.ini copy packaging\agent.ini.template dist\agent.ini >nul
copy packaging\install-agent.bat dist\ >nul
copy packaging\uninstall-agent.bat dist\ >nul

echo.
echo Build complete. Distribute the contents of the 'dist' folder:
echo    dist\dlp-agent.exe          (service worker)
echo    dist\dlp-agent-tray.exe     (tray application)
echo    dist\agent.ini              (EDIT THIS before installing)
echo    dist\install-agent.bat      (run as Administrator)
echo.
goto :eof

:fail
echo.
echo BUILD FAILED - see the error above.
exit /b 1
