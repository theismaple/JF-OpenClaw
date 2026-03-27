"""OpenClaw Web 控制面板"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import json
import subprocess
import sys
import time
import asyncio
import socket
from pathlib import Path
import psutil
from datetime import datetime

app = FastAPI(title="OpenClaw 控制面板")

WATCHDOG_STATUS_FILE = Path.home() / ".openclaw" / "watchdog-status.json"
OPENCLAW_DIR = Path.home() / ".openclaw"


class RestartRequest(BaseModel):
    confirm: bool = True


HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OpenClaw 控制面板</title>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900 min-h-screen">
    <div class="container mx-auto px-4 py-8 max-w-2xl">
        <!-- 头部 -->
        <div class="text-center mb-10">
            <h1 class="text-4xl font-bold text-white mb-2">OpenClaw 控制面板</h1>
            <p class="text-purple-300">Gateway 管理与监控</p>
        </div>

        <!-- 状态卡片 -->
        <div class="bg-white/10 backdrop-blur-lg rounded-2xl p-6 mb-6 border border-white/20">
            <div class="flex items-center justify-between mb-4">
                <h2 class="text-xl font-semibold text-white">Gateway 状态</h2>
                <span id="status-dot" class="w-3 h-3 rounded-full bg-gray-500"></span>
            </div>
            <div id="status-info" class="space-y-2 text-gray-300">
                <p>正在加载...</p>
            </div>
        </div>

        <!-- 控制按钮 -->
        <div class="grid grid-cols-3 gap-4">
            <button onclick="startGateway()"
                class="px-6 py-4 bg-green-500/20 hover:bg-green-500/30 text-green-300 font-semibold rounded-xl transition-all border border-green-500/30">
                ▶️ 启动
            </button>
            <button onclick="restartGateway()"
                class="px-6 py-4 bg-blue-500/20 hover:bg-blue-500/30 text-blue-300 font-semibold rounded-xl transition-all border border-blue-500/30">
                🔄 重启
            </button>
            <button onclick="stopGateway()"
                class="px-6 py-4 bg-red-500/20 hover:bg-red-500/30 text-red-300 font-semibold rounded-xl transition-all border border-red-500/30">
                ⏹️ 停止
            </button>
        </div>

        <!-- 日志 -->
        <div class="mt-6 bg-black/50 rounded-2xl p-4">
            <div class="flex items-center justify-between mb-2">
                <span class="text-gray-400 text-sm">操作日志</span>
                <div class="flex gap-2">
                    <button onclick="viewGatewayLogs()" class="text-xs text-blue-400 hover:text-blue-300">📄 查看 Gateway 日志</button>
                    <button onclick="clearLog()" class="text-xs text-gray-500 hover:text-white">清空</button>
                </div>
            </div>
            <div id="log-content" class="font-mono text-sm text-green-400 space-y-1 max-h-40 overflow-y-auto"></div>
        </div>

        <!-- 自动刷新 -->
        <div class="mt-4 text-center">
            <button onclick="toggleAutoRefresh()" id="auto-refresh-btn"
                class="text-sm text-purple-400 hover:text-purple-300">
                ⏸️ 暂停自动刷新
            </button>
        </div>
    </div>

    <script>
        let autoRefresh = true;
        let refreshInterval;

        function log(message, type = 'info') {
            const content = document.getElementById('log-content');
            const time = new Date().toLocaleTimeString();
            const colors = {
                info: 'text-blue-400',
                success: 'text-green-400',
                error: 'text-red-400'
            };
            content.innerHTML += `<div class="${colors[type]}">[${time}] ${message}</div>`;
            content.scrollTop = content.scrollHeight;
        }

        function clearLog() {
            document.getElementById('log-content').innerHTML = '';
        }

        async function refreshStatus() {
            try {
                const response = await fetch('/api/status');
                const status = await response.json();

                // 更新状态点
                const dot = document.getElementById('status-dot');
                if (status.running) {
                    dot.className = 'w-3 h-3 rounded-full bg-green-500 animate-pulse';
                } else {
                    dot.className = 'w-3 h-3 rounded-full bg-red-500';
                }

                // 更新信息
                const info = document.getElementById('status-info');
                info.innerHTML = `
                    <p><span class="text-gray-400">状态:</span> ${status.running ? '运行中' : '已停止'}</p>
                    <p><span class="text-gray-400">PID:</span> ${status.pid || 'N/A'}</p>
                    <p><span class="text-gray-400">启动时间:</span> ${status.started_at ? new Date(status.started_at).toLocaleString() : 'N/A'}</p>
                    <p><span class="text-gray-400">重启次数:</span> ${status.restarted_count}</p>
                    <p><span class="text-gray-400">最后检查:</span> ${status.last_check ? new Date(status.last_check).toLocaleString() : 'N/A'}</p>
                `;
            } catch (e) {
                console.error('获取状态失败:', e);
            }
        }

        async function startGateway() {
            log('正在启动 Gateway...', 'info');
            try {
                const response = await fetch('/api/start', { method: 'POST' });
                const result = await response.json();
                if (result.success) {
                    log('Gateway 启动成功', 'success');
                } else {
                    log('启动失败: ' + result.error, 'error');
                }
            } catch (e) {
                log('请求失败: ' + e.message, 'error');
            }
        }

        async function restartGateway() {
            if (!confirm('确定要重启 Gateway 吗？')) return;
            log('正在重启 Gateway...', 'info');
            try {
                const response = await fetch('/api/restart', { method: 'POST' });
                const result = await response.json();
                if (result.success) {
                    log('Gateway 重启成功', 'success');
                } else {
                    log('重启失败: ' + result.error, 'error');
                }
            } catch (e) {
                log('请求失败: ' + e.message, 'error');
            }
        }

        async function stopGateway() {
            if (!confirm('确定要停止 Gateway 吗？')) return;
            log('正在停止 Gateway...', 'info');
            try {
                const response = await fetch('/api/stop', { method: 'POST' });
                const result = await response.json();
                if (result.success) {
                    log('Gateway 已停止', 'success');
                } else {
                    log('停止失败: ' + result.error, 'error');
                }
            } catch (e) {
                log('请求失败: ' + e.message, 'error');
            }
        }

        async function viewGatewayLogs() {
            log('正在获取 Gateway 日志...', 'info');
            try {
                const response = await fetch('/api/logs');
                const result = await response.json();
                if (result.success) {
                    log('=== Gateway 日志 (最后 50 行) ===', 'info');
                    result.lines.forEach(line => log(line, 'info'));
                    log('=== 日志结束 ===', 'info');
                } else {
                    log('获取日志失败: ' + result.error, 'error');
                }
            } catch (e) {
                log('请求失败: ' + e.message, 'error');
            }
        }

        function toggleAutoRefresh() {
            autoRefresh = !autoRefresh;
            const btn = document.getElementById('auto-refresh-btn');
            if (autoRefresh) {
                btn.textContent = '⏸️ 暂停自动刷新';
                startAutoRefresh();
            } else {
                btn.textContent = '▶️ 恢复自动刷新';
                clearInterval(refreshInterval);
            }
        }

        function startAutoRefresh() {
            refreshInterval = setInterval(refreshStatus, 3000);
        }

        // 初始化
        refreshStatus();
        startAutoRefresh();
    </script>
</body>
</html>
'''


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(content=HTML_TEMPLATE)


@app.get("/api/status")
async def get_status():
    """获取 Gateway 状态"""
    try:
        # 优先从文件读取
        if WATCHDOG_STATUS_FILE.exists():
            with open(WATCHDOG_STATUS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # 如果文件显示未运行，再检测一次进程
                if not data.get('running'):
                    # 检测是否有 Gateway 进程在运行
                    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                        try:
                            cmdline = proc.info.get('cmdline', [])
                            if cmdline:
                                cmd_str = ' '.join(cmdline)
                                if 'openclaw' in cmd_str.lower() and 'gateway' in cmd_str.lower():
                                    data['running'] = True
                                    data['pid'] = proc.pid
                                    data['detected_at'] = datetime.now().isoformat()
                                    break
                        except:
                            pass
                return data

        # 文件不存在，直接检测进程
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = proc.info.get('cmdline', [])
                if cmdline:
                    cmd_str = ' '.join(cmdline)
                    if 'openclaw' in cmd_str.lower() and 'gateway' in cmd_str.lower():
                        return {
                            "running": True,
                            "pid": proc.pid,
                            "name": "openclaw-gateway",
                            "detected_at": datetime.now().isoformat()
                        }
            except:
                pass

        return {"running": False, "message": "Gateway not running"}
    except Exception as e:
        return {"running": False, "error": str(e)}


@app.post("/api/start")
async def start_gateway():
    """启动 Gateway"""
    try:
        # 设置代理：外网走代理，飞书直连
        os.environ['HTTP_PROXY'] = 'http://127.0.0.1:10808'
        os.environ['HTTPS_PROXY'] = 'http://127.0.0.1:10808'
        os.environ['NO_PROXY'] = 'localhost,127.0.0.1,open.feishu.cn,*.feishu.cn'

        # 检查端口是否被占用
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex(('127.0.0.1', 18789))
        sock.close()
        if result == 0:
            return {"success": False, "error": "端口 18789 已被占用，请检查是否有其他 Gateway 实例在运行"}

        # 检查是否已在运行
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = proc.info.get('cmdline', [])
                if cmdline:
                    cmd_str = ' '.join(cmdline)
                    if 'openclaw' in cmd_str.lower() and 'gateway' in cmd_str.lower():
                        return {"success": True, "message": "Gateway already running", "pid": proc.pid}
            except:
                pass

        # 启动 Gateway - 使用直接 node 启动，绕过 openclaw CLI 的 SIGUSR1 问题
        try:
            node_path = r"D:\Program Files\nodejs\node.exe"
            openclaw_js = os.path.expandvars(r"%APPDATA%\npm\node_modules\openclaw\dist\index.js")
            process = subprocess.Popen(
                [node_path, openclaw_js, "gateway", "--port", "18789"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
            )

            # 等待几秒检查是否真的启动了
            await asyncio.sleep(3)

            # 再次检查
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    cmdline = proc.info.get('cmdline', [])
                    if cmdline:
                        cmd_str = ' '.join(cmdline)
                        if 'openclaw' in cmd_str.lower() and 'gateway' in cmd_str.lower():
                            return {"success": True, "message": "Gateway started", "pid": proc.pid}
                except:
                    pass

            return {"success": False, "error": "Gateway process started but not responding"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}


def cleanup_gateway_processes():
    """清理残留的 Gateway 进程"""
    killed = []
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmdline = proc.info.get('cmdline', [])
            if cmdline:
                cmd_str = ' '.join(cmdline).lower()
                if 'openclaw' in cmd_str and ('gateway' in cmd_str or 'index.js' in cmd_str):
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except:
                        proc.kill()
                        proc.wait()
                    killed.append(proc.pid)
        except:
            pass
    return killed


@app.post("/api/stop")
async def stop_gateway():
    """停止 Gateway"""
    try:
        killed = cleanup_gateway_processes()

        # 更新状态文件，通知 Watchdog 这是手动停止（30秒冷却期）
        if WATCHDOG_STATUS_FILE.exists():
            try:
                with open(WATCHDOG_STATUS_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                data['running'] = False
                data['pid'] = None
                data['manual_stop_until'] = time.time() + 30  # 30秒冷却期
                data['stopped_at'] = datetime.now().isoformat()
                with open(WATCHDOG_STATUS_FILE, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"更新状态文件失败: {e}")

        if killed:
            return {"success": True, "message": f"Gateway stopped (PIDs: {killed})"}
        else:
            return {"success": True, "message": "No Gateway process found"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/restart")
async def restart_gateway():
    """重启 Gateway"""
    try:
        # 先停止并清理
        cleanup_gateway_processes()
        await asyncio.sleep(2)
        # 再启动
        return await start_gateway()
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/api/logs")
async def get_logs():
    """获取 Gateway 日志（最后 50 行）"""
    try:
        log_file = Path.home() / ".openclaw" / "gateway.log"
        if not log_file.exists():
            return {"success": True, "lines": ["日志文件不存在，Gateway 尚未启动或没有输出"]}

        # 读取最后 50 行
        with open(log_file, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
            last_lines = lines[-50:] if len(lines) > 50 else lines
            return {"success": True, "lines": [line.rstrip() for line in last_lines]}
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=18790)
