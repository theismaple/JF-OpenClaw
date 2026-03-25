@echo off
chcp 65001 >nul
title Stop OpenClaw Enhanced Services
echo ==========================================
echo     Stop OpenClaw Enhanced Services
echo ==========================================
echo.

echo [1/3] Stopping Dashboard...
taskkill /f /fi "WINDOWTITLE eq OpenClaw Dashboard*" >nul 2>&1
taskkill /f /im "python.exe" /fi "WINDOWTITLE eq OpenClaw Dashboard*" >nul 2>&1
echo [OK] Dashboard stopped

echo [2/3] Stopping Watchdog...
taskkill /f /fi "WINDOWTITLE eq OpenClaw Watchdog*" >nul 2>&1
python -c "import psutil; [(p.terminate() if hasattr(p, 'terminate') else None) for p in psutil.process_iter(['pid', 'name', 'cmdline']) if 'openclaw-watchdog' in str(p.info.get('cmdline', []))]" >nul 2>&1
echo [OK] Watchdog stopped

echo [3/3] Stopping OpenClaw Gateway...
taskkill /f /fi "WINDOWTITLE eq OpenClaw Gateway*" >nul 2>&1
python -c "import psutil; [(p.terminate() if hasattr(p, 'terminate') else None) for p in psutil.process_iter(['pid', 'name', 'cmdline']) if 'openclaw' in str(p.info.get('cmdline', [])).lower() and 'gateway' in str(p.info.get('cmdline', [])).lower()]" >nul 2>&1
echo [OK] Gateway stopped

echo.
echo ==========================================
echo     All services stopped
echo ==========================================
echo.
pause
