"""OpenClaw Gateway Watchdog - 进程守护"""
import subprocess
import sys
import io
# 修复 Windows 控制台 UTF-8 编码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import os
import signal
import time
import json
import psutil
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict
from dataclasses import dataclass, asdict
import threading
import requests


@dataclass
class ServiceStatus:
    """服务状态"""
    name: str
    running: bool = False
    pid: Optional[int] = None
    started_at: Optional[str] = None
    restarted_count: int = 0
    last_restart: Optional[str] = None
    last_check: Optional[str] = None
    error_message: Optional[str] = None


class OpenClawWatchdog:
    """OpenClaw Gateway 守护器

    三层保护机制：
    1. 进程层：Gateway 崩溃时自动重启
    2. 网络层：HTTP 健康检查，无响应时重启
    3. 控制层：Web 界面手动重启
    """

    def __init__(self):
        self.openclaw_dir = Path.home() / ".openclaw"
        self.process: Optional[subprocess.Popen] = None
        self.status = ServiceStatus(name="openclaw-gateway")
        self._running = False
        self._check_interval = 10  # 检查间隔（秒）
        self._health_url = "http://127.0.0.1:18789/health"
        self._status_file = self.openclaw_dir / "watchdog-status.json"
        self._log_file = self.openclaw_dir / "watchdog.log"

        # 重启限制
        self._max_restarts = 5  # 10 分钟内最大重启次数
        self._restart_window = 600
        self._restart_history: list = []

        # 手动停止冷却期
        self._manual_stop_until = 0  # 在此时间之前不自动重启

    def _log(self, message: str):
        """记录日志 - 同时输出到终端和文件"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] {message}"
        print(log_line, flush=True)  # 输出到终端
        try:
            with open(self._log_file, 'a', encoding='utf-8') as f:
                f.write(log_line + '\n')
                f.flush()  # 立即写入文件
        except Exception as e:
            print(f"[日志写入失败: {e}]")

    def _should_restart(self) -> bool:
        """检查是否应该重启"""
        now = time.time()
        self._restart_history = [t for t in self._restart_history if now - t < self._restart_window]
        if len(self._restart_history) >= self._max_restarts:
            self._log(f"⚠️ 过去 10 分钟内重启超过 {self._max_restarts} 次，暂停自动重启")
            return False
        self._restart_history.append(now)
        return True

    def _save_status(self):
        """保存状态"""
        with open(self._status_file, 'w', encoding='utf-8') as f:
            json.dump(asdict(self.status), f, ensure_ascii=False, indent=2)

    def _is_gateway_running(self) -> bool:
        """检查 Gateway 是否在运行"""
        # 方法1：检查进程
        if self.process and self.process.poll() is None:
            return True

        # 方法2：查找已有的 openclaw gateway 进程（包括 node 直接启动的）
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = proc.info.get('cmdline', [])
                if cmdline:
                    cmd_str = ' '.join(cmdline).lower()
                    # 检测 openclaw gateway 或 node index.js gateway
                    if ('openclaw' in cmd_str and 'gateway' in cmd_str) or \
                       ('node' in cmd_str and 'openclaw' in cmd_str and 'index.js' in cmd_str):
                        # 更新状态中的 PID
                        if self.status.pid != proc.pid:
                            self.status.pid = proc.pid
                            self.status.running = True
                            self._save_status()
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return False

    def _health_check(self) -> bool:
        """HTTP 健康检查 - 先检查端口是否监听"""
        # 首先检查端口是否监听（更宽容）
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            result = sock.connect_ex(('127.0.0.1', 18789))
            sock.close()
            if result == 0:
                # 端口在监听，认为健康
                return True
        except:
            pass

        # 端口不通，尝试 HTTP 检查
        try:
            response = requests.get(self._health_url, timeout=5)
            return response.status_code == 200
        except:
            # 尝试检查根路径
            try:
                response = requests.get("http://127.0.0.1:18789/", timeout=5)
                return response.status_code in [200, 302, 404]
            except:
                return False

    def _cleanup_residual_processes(self):
        """清理残留的 Gateway 进程"""
        self._log("🧹 清理残留进程...")
        killed = 0
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = proc.info.get('cmdline', [])
                if cmdline:
                    cmd_str = ' '.join(cmdline).lower()
                    # 检查是否包含 openclaw 和 gateway
                    if 'openclaw' in cmd_str and ('gateway' in cmd_str or 'index.js' in cmd_str):
                        self._log(f"  终止残留进程 PID: {proc.pid}")
                        proc.terminate()
                        try:
                            proc.wait(timeout=3)
                            killed += 1
                        except psutil.TimeoutExpired:
                            proc.kill()
                            proc.wait()
                            killed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            except Exception as e:
                self._log(f"  终止进程失败: {e}")

        if killed > 0:
            self._log(f"✅ 已清理 {killed} 个残留进程")
            time.sleep(1)  # 等待资源释放
        else:
            self._log("没有残留进程需要清理")

    def start_gateway(self) -> bool:
        """启动 Gateway"""
        if self._is_gateway_running():
            self._log("Gateway 已在运行中")
            self.status.running = True
            self._save_status()
            return True

        if not self._should_restart():
            self.status.error_message = "重启次数过多，已暂停"
            self._save_status()
            return False

        try:
            self._log("🚀 正在启动 OpenClaw Gateway...")

            # 设置代理：外网走代理，飞书直连
            os.environ['HTTP_PROXY'] = 'http://127.0.0.1:10808'
            os.environ['HTTPS_PROXY'] = 'http://127.0.0.1:10808'
            os.environ['NO_PROXY'] = 'localhost,127.0.0.1,open.feishu.cn,*.feishu.cn'
            self._log("代理设置: HTTP_PROXY=http://127.0.0.1:10808, NO_PROXY=open.feishu.cn")

            # 先清理残留进程
            self._cleanup_residual_processes()

            # 日志文件路径
            self._gateway_log_file = self.openclaw_dir / "gateway.log"
            self._gateway_log_fh = open(self._gateway_log_file, 'a', encoding='utf-8', errors='replace')

            # 启动 Gateway - 使用直接 node 启动，绕过 openclaw CLI 的 SIGUSR1 问题
            node_path = r"D:\Program Files\nodejs\node.exe"
            openclaw_js = os.path.expandvars(r"%APPDATA%\npm\node_modules\openclaw\dist\index.js")
            self._log(f"正在执行命令: node {openclaw_js} gateway --port 18789")

            if sys.platform == 'win32':
                import subprocess
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

                self.process = subprocess.Popen(
                    [node_path, openclaw_js, "gateway", "--port", "18789"],
                    stdout=self._gateway_log_fh,
                    stderr=subprocess.STDOUT,
                    startupinfo=startupinfo,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
                )
            else:
                self.process = subprocess.Popen(
                    ["openclaw", "gateway"],
                    stdout=self._gateway_log_fh,
                    stderr=subprocess.STDOUT
                )

            self._log(f"Gateway 进程已启动 (PID: {self.process.pid})，等待服务就绪...")

            # 等待启动（最多30秒）
            for i in range(30):
                time.sleep(1)
                if self._is_gateway_running():
                    self.status.running = True
                    self.status.pid = self.process.pid
                    self.status.started_at = datetime.now().isoformat()
                    self.status.restarted_count += 1
                    self.status.last_restart = datetime.now().isoformat()
                    self.status.error_message = None
                    self._save_status()
                    self._log(f"✅ Gateway 已启动 (PID: {self.status.pid})")
                    return True
                else:
                    # 检查进程是否还在
                    if self.process.poll() is not None:
                        exit_code = self.process.poll()
                        self._log(f"❌ Gateway 进程已退出，返回码: {exit_code}")
                        # 尝试直接启动看错误
                        self._log("尝试直接执行 openclaw gateway 查看错误...")
                        try:
                            result = subprocess.run(
                                ["openclaw", "gateway"],
                                capture_output=True,
                                timeout=5
                            )
                            # 使用 gbk 解码，因为 Windows 中文系统通常使用 gbk
                            stderr_text = result.stderr.decode('gbk', errors='replace') if result.stderr else ''
                            stdout_text = result.stdout.decode('gbk', errors='replace') if result.stdout else ''
                            if stderr_text:
                                self._log(f"错误输出: {stderr_text[:500]}")
                            if stdout_text:
                                self._log(f"标准输出: {stdout_text[:500]}")
                        except Exception as e2:
                            self._log(f"直接执行也失败: {e2}")
                        raise Exception(f"Gateway 进程退出，返回码: {exit_code}")

            # 超时
            raise Exception("Gateway 启动超时")

        except Exception as e:
            self._log(f"❌ 启动 Gateway 失败: {e}")
            self.status.running = False
            self.status.error_message = str(e)
            self._save_status()
            return False
            self.status.running = False
            self.status.error_message = str(e)
            self._save_status()
            return False

    def stop_gateway(self) -> bool:
        """停止 Gateway"""
        self._log("正在停止 Gateway...")

        # 设置手动停止冷却期（30秒内不自动重启）
        self._manual_stop_until = time.time() + 30

        # 停止我们启动的进程
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except:
                try:
                    self.process.kill()
                    self.process.wait()
                except:
                    pass
            self.process = None

        # 停止所有 openclaw gateway 进程
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = proc.info.get('cmdline', [])
                if cmdline and 'openclaw' in ' '.join(cmdline).lower() and 'gateway' in ' '.join(cmdline).lower():
                    self._log(f"终止进程 PID: {proc.pid}")
                    proc.terminate()
                    proc.wait(timeout=5)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
                pass
            except Exception as e:
                self._log(f"终止进程失败: {e}")

        self.status.running = False
        self.status.pid = None
        self._save_status()
        self._log("✅ Gateway 已停止")
        return True

    def restart_gateway(self, reason: str = "未知原因") -> bool:
        """重启 Gateway"""
        self._log("🔄 正在重启 Gateway...")
        self.stop_gateway()
        time.sleep(2)
        success = self.start_gateway()
        
        # 发送重启通知
        self._send_restart_notification(reason, success)
        
        return success

    def _send_restart_notification(self, reason: str, success: bool):
        """发送重启通知到 QQBot"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            status_icon = "✅" if success else "❌"
            status_text = "成功" if success else "失败"

            # 构建通知消息
            message = f"""🔄 Gateway 自动重启通知
时间：{timestamp}
原因：{reason}
状态：{status_icon} 重启{status_text}"""

            # 使用 openclaw 完整路径发送
            openclaw_cmd = os.path.expandvars(r"%APPDATA%\npm\openclaw.cmd")
            if not os.path.exists(openclaw_cmd):
                # 尝试使用 npm 直接运行
                openclaw_cmd = "npx"
                args = ["openclaw", "message", "send", "--channel", "qqbot",
                       "--to", "qqbot:c2c:4D135616AD26C602F6B8CEED49D6E9FB",
                       "--message", message]
            else:
                args = ["message", "send", "--channel", "qqbot",
                       "--to", "qqbot:c2c:4D135616AD26C602F6B8CEED49D6E9FB",
                       "--message", message]

            cmd = [openclaw_cmd] + args

            # 静默执行，不阻塞 Watchdog
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
            )

            self._log(f"📱 已发送重启通知")
        except Exception as e:
            self._log(f"⚠️ 发送通知失败：{e}")

    def monitor(self):
        """监控循环"""
        self._log("🔍 Watchdog 监控已启动")
        health_fail_count = 0  # 健康检查失败计数

        while self._running:
            try:
                self.status.last_check = datetime.now().isoformat()

                # 从状态文件读取手动停止标记
                try:
                    with open(self._status_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        manual_stop_until = data.get('manual_stop_until', 0)
                        if manual_stop_until > self._manual_stop_until:
                            self._manual_stop_until = manual_stop_until
                except:
                    pass

                # 检查进程状态
                if not self._is_gateway_running():
                    # 检查是否在手动停止冷却期
                    if time.time() < self._manual_stop_until:
                        remaining = int(self._manual_stop_until - time.time())
                        self._log(f"⏸️ 手动停止冷却中，剩余 {remaining} 秒，暂不自动重启")
                    else:
                        self._log("⚠️ Gateway 进程已退出")
                        health_fail_count = 0
                        if self._should_restart():
                            self._log("🔄 自动重启 Gateway...")
                            self.restart_gateway(reason="进程已退出")
                else:
                    # HTTP 健康检查
                    if not self._health_check():
                        health_fail_count += 1
                        if health_fail_count >= 3:  # 连续3次失败才重启
                            self._log("⚠️ Gateway HTTP 连续3次无响应")
                            health_fail_count = 0
                            if self._should_restart():
                                self._log("🔄 自动重启 Gateway...")
                                self.restart_gateway(reason="HTTP 无响应（连续 3 次）")
                        else:
                            self._log(f"⚠️ Gateway HTTP 无响应 ({health_fail_count}/3)")
                    else:
                        health_fail_count = 0  # 成功则重置计数

                self._save_status()
                time.sleep(self._check_interval)

            except Exception as e:
                self._log(f"监控异常: {e}")
                time.sleep(self._check_interval)

    def run(self):
        """运行 Watchdog"""
        self._running = True

        # 启动 Gateway
        self.start_gateway()

        # 启动监控线程
        monitor_thread = threading.Thread(target=self.monitor, daemon=True)
        monitor_thread.start()

        # 保持运行
        try:
            while self._running:
                time.sleep(1)
        except KeyboardInterrupt:
            self._log("收到停止信号")
            self.stop()

    def stop(self):
        """停止 Watchdog"""
        self._running = False
        self.stop_gateway()
        self._log("Watchdog 已停止")

    def get_status(self) -> Dict:
        """获取状态"""
        return asdict(self.status)


def main():
    """主函数"""
    watchdog = OpenClawWatchdog()

    # 信号处理
    def signal_handler(sig, frame):
        print("\n收到停止信号，正在清理...")
        watchdog.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    watchdog.run()


if __name__ == "__main__":
    main()
