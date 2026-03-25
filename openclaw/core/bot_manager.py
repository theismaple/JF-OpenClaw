"""Bot 管理器 - 统一管理所有 Bot 服务"""
import asyncio
import yaml
import signal
import sys
from pathlib import Path
from typing import Dict
import logging

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(Path(__file__).parent.parent / "logs" / "bot_manager.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class BotManager:
    """Bot 管理器"""

    def __init__(self):
        self.config = None
        self.bots: Dict = {}
        self.running = False

    def load_config(self):
        """加载配置"""
        config_file = Path(__file__).parent.parent / "config" / "bots.yaml"
        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                self.config = yaml.safe_load(f)
            logger.info("配置加载成功")
        else:
            logger.error("配置文件不存在")
            sys.exit(1)

    async def start_bots(self):
        """启动所有启用的 Bot"""
        from core.ai_client import AliyunClient, ConversationManager

        # 创建 AI 客户端
        aliyun_config = self.config.get('aliyun', {})
        ai_client = AliyunClient(
            api_key=aliyun_config['api_key'],
            model=aliyun_config.get('model', 'qwen-plus'),
            base_url=aliyun_config.get('base_url')
        )
        conversation_mgr = ConversationManager()

        tasks = []

        # 启动 QQ Bot
        if self.config.get('qq', {}).get('enabled'):
            logger.info("正在启动 QQ Bot...")
            from bots.qq.bot import QQBot
            qq_bot = QQBot(
                self.config['qq'],
                ai_client,
                conversation_mgr
            )
            self.bots['qq'] = qq_bot
            tasks.append(asyncio.create_task(qq_bot.start()))

        # 启动飞书 Bot
        if self.config.get('feishu', {}).get('enabled'):
            logger.info("正在启动飞书 Bot...")
            from bots.feishu.bot import FeishuBot
            feishu_bot = FeishuBot(
                self.config['feishu'],
                ai_client,
                conversation_mgr
            )
            self.bots['feishu'] = feishu_bot
            tasks.append(asyncio.create_task(feishu_bot.start()))

        if tasks:
            logger.info(f"已启动 {len(tasks)} 个 Bot")
            await asyncio.gather(*tasks)
        else:
            logger.warning("没有启用的 Bot")

    async def stop_bots(self):
        """停止所有 Bot"""
        logger.info("正在停止所有 Bot...")
        for name, bot in self.bots.items():
            try:
                await bot.stop()
                logger.info(f"{name} Bot 已停止")
            except Exception as e:
                logger.error(f"停止 {name} Bot 失败: {e}")

    async def run(self):
        """运行管理器"""
        self.load_config()
        self.running = True

        # 设置信号处理
        def signal_handler(sig, frame):
            logger.info("收到停止信号")
            self.running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        try:
            await self.start_bots()
        except Exception as e:
            logger.error(f"Bot 运行错误: {e}")
        finally:
            await self.stop_bots()


async def main():
    """主函数"""
    manager = BotManager()
    await manager.run()


if __name__ == "__main__":
    asyncio.run(main())
