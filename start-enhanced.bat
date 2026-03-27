@echo off
chcp 65001 >nul
title OpenClaw Enhanced Manager
echo ==========================================
echo     OpenClaw Enhanced Manager v1.0
echo ==========================================
echo.
echo This tool adds 3-layer protection to OpenClaw:
echo 1. Process Guardian: Auto-restart on crash
echo 2. Health Check: Auto-restart on no response
echo 3. Web Control: Visual management
echo.

REM Check Python
python --version >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Python not found. Please install Python first.
    pause
    exit /b 1
)

REM Install dependencies
echo [1/3] Checking dependencies...
python -c "import psutil, fastapi, uvicorn" >nul 2>&1
if %errorLevel% neq 0 (
    echo Installing dependencies...
    python -m pip install psutil fastapi uvicorn httpx -q
)
echo [OK] Dependencies ready

REM Start Dashboard
echo [2/3] Starting Web Dashboard...
start "OpenClaw Dashboard" cmd /k "cd /d "%~dp0" && python openclaw-dashboard.py"
echo [OK] Dashboard started at http://localhost:18793

REM Start Watchdog
echo [3/3] Starting Watchdog daemon...
start "OpenClaw Watchdog" cmd /k "cd /d "%~dp0" && python -u openclaw-watchdog.py"
echo [OK] Watchdog started

echo.
echo ==========================================
echo     All services started
echo ==========================================
echo.
echo Opening browser...
start http://localhost:18793
echo.
echo DO NOT CLOSE THIS WINDOW
echo It will keep services running.
echo.
pause
