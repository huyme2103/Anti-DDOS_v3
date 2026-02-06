@echo off
title Anti-DDoS Proxy v3.0
echo ============================================
echo   Anti-DDoS TCP Proxy v3.0 Launcher
echo ============================================
echo.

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

echo [ERROR] Python not found. Install Python 3.8+ or compile with PyInstaller:
echo     pip install pyinstaller
echo     pyinstaller --onefile anti_ddos_proxy.py --name Anti-DDOS_Win_v3.exe
echo.

:end
pause
