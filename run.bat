@echo off
title Anti-DDoS Proxy v3.0
echo ============================================
echo   Anti-DDoS TCP Proxy v3.0 Launcher
echo ============================================
echo.

REM Try compiled EXE first
if exist "%~dp0Anti-DDOS_Win.exe" (
    echo [*] Running compiled EXE...
    "%~dp0Anti-DDOS_Win.exe"
    goto :end
)

REM Check if Python is available
python --version >nul 2>&1
if %errorlevel%==0 (
    echo [*] Running with Python...
    python "%~dp0anti_ddos_proxy.py"
    goto :end
)

REM Fallback: try py launcher
py --version >nul 2>&1
if %errorlevel%==0 (
    echo [*] Running with py launcher...
    py "%~dp0anti_ddos_proxy.py"
    goto :end
)

echo [ERROR] Python not found. Install Python 3.8+ or use Anti-DDOS_Win.exe
echo.

:end
pause