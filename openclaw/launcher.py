"""OpenClaw 启动器 - 增强版"""
import subprocess
import sys
import os
import webbrowser
import time
from pathlib import Path


def check_dependencies():
    """检查依赖是否安装"""
    required = ['fastapi', 'uvicorn', 'httpx', 'pyyaml', 'pydantic', 'websockets', 'psutil']
    missing = []

    for package in required:
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing.append(package)

    if missing:
        print(f"Installing dependencies: {', '.join(missing)}")
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q'] + missing)
        print("Dependencies installed")


def start_web_dashboard():
    """启动 Web Dashboard"""
    core_dir = Path(__file__).parent / "core"
    log_file = Path(__file__).parent / "logs" / "dashboard.log"
    log_file.parent.mkdir(exist_ok=True)

    with open(log_file, 'a') as f:
        process = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'openclaw-dashboard:app', '--host', '0.0.0.0', '--port', '18790'],
            cwd=str(core_dir),
            stdout=f,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        )

    return process


def start_watchdog():
    """启动 Watchdog"""
    core_dir = Path(__file__).parent / "core"
    log_file = Path(__file__).parent / "logs" / "watchdog.log"
    log_file.parent.mkdir(exist_ok=True)

    with open(log_file, 'a') as f:
        process = subprocess.Popen(
            [sys.executable, '-m', 'openclaw-watchdog'],
            cwd=str(core_dir),
            stdout=f,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        )

    return process


def main():
    """主函数"""
    print("=" * 50)
    print("    OpenClaw Enhanced Manager")
    print("=" * 50)
    print()

    # 检查依赖
    check_dependencies()

    # 启动 Dashboard
    print("Starting Web Dashboard...")
    dashboard_process = start_web_dashboard()

    # 等待服务启动
    time.sleep(2)

    # 启动 Watchdog（会自动启动 Gateway）
    print("Starting Watchdog...")
    watchdog_process = start_watchdog()

    # 打开浏览器
    print("Opening browser...")
    webbrowser.open('http://localhost:18790')

    print()
    print("=" * 50)
    print("    All services started")
    print("=" * 50)
    print()
    print("URLs:")
    print("   - Gateway:    http://localhost:18789")
    print("   - Dashboard:  http://localhost:18790")
    print()
    print("Features:")
    print("   - Auto-restart on crash")
    print("   - Health check monitoring")
    print("   - Web-based control panel")
    print()
    print("Press Ctrl+C to stop")
    print()

    try:
        while True:
            time.sleep(1)
            if dashboard_process.poll() is not None:
                print("Dashboard exited")
                break
            if watchdog_process.poll() is not None:
                print("Watchdog exited")
                break
    except KeyboardInterrupt:
        print("\nStopping services...")
        dashboard_process.terminate()
        watchdog_process.terminate()
        dashboard_process.wait()
        watchdog_process.wait()
        print("Services stopped")


if __name__ == '__main__':
    main()
