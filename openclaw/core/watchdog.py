"""Bot Watchdog - 进程守护和自动重启"""
import asyncio
import subprocess
import sys
import signal
import time
import json
from pathlib import Path
from typing import Dict, Optional
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class BotStatus:
    """Bot 运行状态"""
    name: str
    running: bool = False
    pid: Optional[int] = None
    started_at: Optional[str] = None
    restarted_count: int = 0
    last_restart: Optional[str] = None
    error_message: Optional[str] = None


class BotWatchdog:
    """Bot 进程守护器

    职责：
    1. 监控 Bot 进程，崩溃/停止时自动重启
    2. 支持配置热重载（收到信号后重启）
    3. 记录重启历史，避免频繁重启死循环
    4. 提供状态查询接口
    """

    def __init__(self):
        self.processes: Dict[str, subprocess.Popen] = {}
        self.status: Dict[str, BotStatus] = {}
        self._running = False
        self._check_interval = 5  # 检查间隔（秒）
        self._max_restarts = 10  # 10 分钟内最大重启次数
        self._restart_window = 600  # 10 分钟
        self._restart_history: Dict[str, list] = {}  # 记录重启时间

        # 状态文件
        self._status_file = Path(__file__).parent.parent / "logs" / "watchdog_status.json"
        self._status_file.parent.mkdir(exist_ok=True)

    def _should_restart(self, name: str) -> bool:
        """检查是否应该重启（防止死循环）"""
        now = time.time()

        if name not in self._restart_history:
            self._restart_history[name] = []

        # 清理过期记录
        self._restart_history[name] = [
            t for t in self._restart_history[name]
            if now - t < self._restart_window
        ]

        # 检查是否超过限制
        if len(self._restart_history[name]) >= self._max_restarts:
            print(f"⚠️ {name} 在过去 10 分钟内重启超过 {self._max_restarts} 次，暂停自动重启")
            return False

        self._restart_history[name].append(now)
        return True

    def _save_status(self):
        """保存状态到文件"""
        data = {
            name: asdict(status)
            for name, status in self.status.items()
        }
        with open(self._status_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load_status(self):
        """从文件加载状态"""
        if self._status_file.exists():
            try:
                with open(self._status_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for name, status_data in data.items():
                        self.status[name] = BotStatus(**status_data)
            except Exception as e:
                print(f"加载状态文件失败: {e}")

    def start_bot(self, name: str, module: str, config: dict) -> bool:
        """启动单个 Bot"""
        if name in self.processes and self.processes[name].poll() is None:
            print(f"{name} 已经在运行中")
            return True

        # 检查重启限制
        if not self._should_restart(name):
            self.status[name] = BotStatus(
                name=name,
                running=False,
                error_message="重启次数过多，已暂停"
            )
            self._save_status()
            return False

        try:
            # 构建启动命令
            log_file = Path(__file__).parent.parent / "logs" / f"{name.lower()}.log"

            # 使用 Python 启动 Bot 进程
            cmd = [
                sys.executable, "-c",
                f"""
import asyncio
import sys
sys.path.insert(0, '{Path(__file__).parent.parent}')

from core.ai_client import AliyunClient, ConversationManager
from bots.{name.lower()}.bot import {name}Bot
import yaml

# 加载配置
with open('{Path(__file__).parent.parent}/config/bots.yaml', 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 创建客户端
aliyun_config = config.get('aliyun', {{}})
ai_client = AliyunClient(
    api_key=aliyun_config['api_key'],
    model=aliyun_config.get('model', 'qwen-plus')
)
conversation_mgr = ConversationManager()

# 创建 Bot
bot_config = config.get('{name.lower()}', {{}})
bot = {name}Bot(bot_config, ai_client, conversation_mgr)

# 运行
async def main():
    try:
        await bot.start()
    except KeyboardInterrupt:
        await bot.stop()

asyncio.run(main())
                """
            ]

            # 启动进程
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"\n{'='*50}\n[{datetime.now()}] 启动 {name} Bot\n{'='*50}\n")
                process = subprocess.Popen(
                    cmd,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
                )

            self.processes[name] = process

            # 更新状态
            if name not in self.status:
                self.status[name] = BotStatus(name=name)

            self.status[name].running = True
            self.status[name].pid = process.pid
            self.status[name].started_at = datetime.now().isoformat()
            self.status[name].restarted_count += 1
            self.status[name].last_restart = datetime.now().isoformat()
            self.status[name].error_message = None

            self._save_status()

            print(f"✅ {name} Bot 已启动 (PID: {process.pid})")
            return True

        except Exception as e:
            print(f"❌ 启动 {name} 失败: {e}")
            self.status[name] = BotStatus(
                name=name,
                running=False,
                error_message=str(e)
            )
            self._save_status()
            return False

    def stop_bot(self, name: str) -> bool:
        """停止单个 Bot"""
        if name not in self.processes:
            print(f"{name} 未在运行")
            return True

        process = self.processes[name]

        try:
            # 先尝试优雅终止
            if sys.platform == 'win32':
                process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                process.terminate()

            # 等待 5 秒
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # 强制终止
                process.kill()
                process.wait()

            del self.processes[name]

            if name in self.status:
                self.status[name].running = False
                self.status[name].pid = None
                self._save_status()

            print(f"✅ {name} Bot 已停止")
            return True

        except Exception as e:
            print(f"❌ 停止 {name} 失败: {e}")
            return False

    def restart_bot(self, name: str, module: str, config: dict) -> bool:
        """重启单个 Bot"""
        print(f"🔄 正在重启 {name}...")
        self.stop_bot(name)
        time.sleep(2)  # 等待资源释放
        return self.start_bot(name, module, config)

    async def monitor(self):
        """监控循环"""
        print("🔍 Watchdog 监控已启动")

        while self._running:
            for name, process in list(self.processes.items()):
                # 检查进程是否还在运行
                ret_code = process.poll()

                if ret_code is not None:
                    # 进程已退出
                    print(f"⚠️ {name} 进程已退出 (返回码: {ret_code})")

                    if self._running and self._should_restart(name):
                        print(f"🔄 自动重启 {name}...")
                        # 重新加载配置
                        import yaml
                        try:
                            with open(Path(__file__).parent.parent / 'config' / 'bots.yaml', 'r', encoding='utf-8') as f:
                                config = yaml.safe_load(f)

                            if config.get(name.lower(), {}).get('enabled', False):
                                self.start_bot(name, name.lower(), config.get(name.lower(), {}))
                            else:
                                print(f"{name} 已被禁用，跳过重启")
                        except Exception as e:
                            print(f"重启 {name} 失败: {e}")

            self._save_status()
            await asyncio.sleep(self._check_interval)

    async def run(self, auto_start: bool = True):
        """运行 Watchdog"""
        self._running = True
        self._load_status()

        # 加载配置并自动启动启用的 Bot
        if auto_start:
            import yaml
            try:
                with open(Path(__file__).parent.parent / 'config' / 'bots.yaml', 'r', encoding='utf-8') as f:
                    config = yaml.safe_load(f)

                for name in ['QQ', 'Feishu']:
                    bot_config = config.get(name.lower(), {})
                    if bot_config.get('enabled', False):
                        print(f"正在启动 {name} Bot...")
                        self.start_bot(name, name.lower(), bot_config)
                        await asyncio.sleep(2)  # 错开启动时间

            except Exception as e:
                print(f"自动启动失败: {e}")

        # 启动监控循环
        try:
            await self.monitor()
        except asyncio.CancelledError:
            print("Watchdog 监控已取消")

    def stop_all(self):
        """停止所有 Bot"""
        print("正在停止所有 Bot...")
        self._running = False

        for name in list(self.processes.keys()):
            self.stop_bot(name)

        print("所有 Bot 已停止")

    def get_status(self) -> Dict:
        """获取所有 Bot 状态"""
        # 更新运行状态
        for name, process in self.processes.items():
            if name in self.status:
                self.status[name].running = process.poll() is None

        return {
            name: asdict(status)
            for name, status in self.status.items()
        }


# 全局 watchdog 实例
_watchdog: Optional[BotWatchdog] = None


def get_watchdog() -> BotWatchdog:
    """获取 Watchdog 实例"""
    global _watchdog
    if _watchdog is None:
        _watchdog = BotWatchdog()
    return _watchdog


async def main():
    """Watchdog 主入口"""
    watchdog = get_watchdog()

    # 设置信号处理
    def signal_handler(sig, frame):
        print("\n收到停止信号，正在清理...")
        watchdog.stop_all()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    await watchdog.run()


if __name__ == "__main__":
    asyncio.run(main())
