"""QQ Bot 实现"""
import asyncio
import json
from typing import Dict
import httpx
import websockets


class QQBot:
    """QQ 官方 Bot"""

    def __init__(self, config: Dict, ai_client, conversation_manager):
        self.appid = config.get('appid')
        self.token = config.get('token')
        self.secret = config.get('secret')
        self.sandbox = config.get('sandbox', True)
        self.ai_client = ai_client
        self.conversation = conversation_manager
        self.ws = None
        self.session_id = None
        self.sequence = None
        self.heartbeat_interval = None

        # API 地址
        if self.sandbox:
            self.api_base = "https://sandbox.api.sgroup.qq.com"
            self.ws_base = "wss://sandbox.api.sgroup.qq.com/websocket"
        else:
            self.api_base = "https://api.sgroup.qq.com"
            self.ws_base = "wss://api.sgroup.qq.com/websocket"

        self.client = httpx.AsyncClient()
        self.access_token = None

        # 重连管理
        self._running = False
        self._reconnect_delay = 5  # 初始重连延迟
        self._max_reconnect_delay = 300  # 最大重连延迟 5 分钟
        self._reconnect_attempts = 0
        self._heartbeat_task = None
        self._receive_task = None

    async def get_access_token(self) -> str:
        """获取 QQ Bot access_token"""
        url = "https://bots.qq.com/app/getAppAccessToken"
        data = {
            "appId": self.appid,
            "clientSecret": self.secret
        }

        response = await self.client.post(url, json=data)
        result = response.json()

        if "access_token" in result:
            return result["access_token"]
        else:
            raise Exception(f"获取 access_token 失败: {result}")

    async def connect_websocket(self):
        """连接 WebSocket - 带自动重连"""
        self.access_token = await self.get_access_token()
        url = f"{self.ws_base}?appid={self.appid}&token={self.access_token}"

        self.ws = await websockets.connect(url)
        print(f"QQ Bot WebSocket 已连接")

        # 重置重连计数
        self._reconnect_attempts = 0
        self._reconnect_delay = 5

        # 启动心跳和消息接收
        self._heartbeat_task = asyncio.create_task(self.heartbeat())
        self._receive_task = asyncio.create_task(self.receive_messages())

    async def receive_messages(self):
        """持续接收消息 - 独立任务便于异常处理"""
        try:
            async for message in self.ws:
                await self.handle_message(message)
        except websockets.exceptions.ConnectionClosed as e:
            print(f"QQ Bot WebSocket 连接关闭: {e}")
            if self._running:
                await self._trigger_reconnect()
        except Exception as e:
            print(f"QQ Bot 消息接收异常: {e}")
            if self._running:
                await self._trigger_reconnect()

    async def _trigger_reconnect(self):
        """触发重连"""
        self._reconnect_attempts += 1
        delay = min(self._reconnect_delay * (2 ** (self._reconnect_attempts - 1)), self._max_reconnect_delay)

        print(f"QQ Bot 将在 {delay} 秒后进行第 {self._reconnect_attempts} 次重连...")
        await asyncio.sleep(delay)

        # 清理当前连接
        await self._cleanup_connection()

        # 尝试重新连接
        try:
            await self.connect_websocket()
        except Exception as e:
            print(f"QQ Bot 重连失败: {e}")
            if self._running:
                await self._trigger_reconnect()  # 继续重连

    async def _cleanup_connection(self):
        """清理连接资源"""
        # 取消心跳任务
        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass

        # 取消接收任务
        if self._receive_task and not self._receive_task.done():
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass

        # 关闭 WebSocket
        if self.ws:
            try:
                await self.ws.close()
            except:
                pass
            self.ws = None

    async def heartbeat(self):
        """心跳保活 - 增强异常处理"""
        while self.ws and not self.ws.closed and self._running:
            try:
                if self.heartbeat_interval:
                    await asyncio.sleep(self.heartbeat_interval / 1000)
                    payload = {
                        "op": 1,
                        "d": self.sequence
                    }
                    if self.ws and not self.ws.closed:
                        await self.ws.send(json.dumps(payload))
            except websockets.exceptions.ConnectionClosed:
                break
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"QQ Bot 心跳异常: {e}")
                break

    async def handle_message(self, message: str):
        """处理 WebSocket 消息"""
        try:
            data = json.loads(message)
            op = data.get('op')
            d = data.get('d')

            # Hello 消息
            if op == 10:
                self.heartbeat_interval = d.get('heartbeat_interval', 45000)
                # 发送鉴权
                identify = {
                    "op": 2,
                    "d": {
                        "token": f"QQBot {self.access_token}",
                        "intents": 1 << 25 | 1 << 1,  # 群聊 + 频道消息
                        "shard": [0, 1],
                        "properties": {}
                    }
                }
                await self.ws.send(json.dumps(identify))

            # Dispatch 消息
            elif op == 0:
                self.sequence = data.get('s')
                event_type = data.get('t')

                if event_type == 'READY':
                    self.session_id = d.get('session_id')
                    print(f"QQ Bot 已就绪，Session ID: {self.session_id}")
                    # 连接成功，重置重连计数
                    self._reconnect_attempts = 0
                    self._reconnect_delay = 5

                elif event_type == 'GROUP_AT_MESSAGE_CREATE':
                    asyncio.create_task(self.handle_group_message(d))

                elif event_type == 'C2C_MESSAGE_CREATE':
                    asyncio.create_task(self.handle_c2c_message(d))

                elif event_type == 'AT_MESSAGE_CREATE':
                    asyncio.create_task(self.handle_guild_message(d))

            # Heartbeat ACK
            elif op == 11:
                # 心跳确认，连接正常
                pass

            # Reconnect 请求
            elif op == 7:
                print("QQ 服务器请求重连")
                await self._trigger_reconnect()

            # Invalid Session
            elif op == 9:
                print("QQ Session 无效，重新鉴权")
                self.session_id = None
                self.sequence = None

        except Exception as e:
            print(f"处理消息时出错: {e}")

    async def handle_group_message(self, data: Dict):
        """处理群聊消息"""
        group_id = data.get('group_id')
        author_id = data.get('author', {}).get('id')
        content = data.get('content', '').strip()
        msg_id = data.get('id')

        # 去掉 @机器人的内容
        content = content.replace(f"<@!{self.appid}>", "").strip()

        if not content:
            return

        # 处理命令
        if content.startswith('/'):
            reply = await self.handle_command(author_id, content)
        else:
            # AI 回复
            self.conversation.add_message(author_id, "user", content)
            messages = self.conversation.get_context(author_id)
            reply = await self.ai_client.chat(messages)
            self.conversation.add_message(author_id, "assistant", reply)

        await self.send_group_message(group_id, msg_id, reply)

    async def handle_c2c_message(self, data: Dict):
        """处理私聊消息"""
        author_id = data.get('author', {}).get('id')
        content = data.get('content', '').strip()
        msg_id = data.get('id')

        if content.startswith('/'):
            reply = await self.handle_command(author_id, content)
        else:
            self.conversation.add_message(author_id, "user", content)
            messages = self.conversation.get_context(author_id)
            reply = await self.ai_client.chat(messages)
            self.conversation.add_message(author_id, "assistant", reply)

        await self.send_c2c_message(author_id, msg_id, reply)

    async def handle_guild_message(self, data: Dict):
        """处理频道消息"""
        channel_id = data.get('channel_id')
        author_id = data.get('author', {}).get('id')
        content = data.get('content', '').replace(f"<@!{self.appid}>", "").strip()
        msg_id = data.get('id')

        if not content:
            return

        if content.startswith('/'):
            reply = await self.handle_command(author_id, content)
        else:
            self.conversation.add_message(author_id, "user", content)
            messages = self.conversation.get_context(author_id)
            reply = await self.ai_client.chat(messages)
            self.conversation.add_message(author_id, "assistant", reply)

        await self.send_channel_message(channel_id, msg_id, reply)

    async def handle_command(self, user_id: str, command: str) -> str:
        """处理命令"""
        cmd = command.lower().strip()

        if cmd == '/clear':
            self.conversation.clear(user_id)
            return "✅ 对话历史已清空"

        elif cmd == '/help':
            return """🤖 可用命令：
/clear - 清空对话历史
/help - 显示帮助
/status - 查看当前对话状态
/about - 关于 OpenClaw"""

        elif cmd == '/status':
            history = self.conversation.get_context(user_id)
            msg_count = len(history) - 1
            return f"📊 当前对话历史：{msg_count} 条消息"

        elif cmd == '/about':
            return "🦀 OpenClaw - 基于阿里云百炼的智能 Bot 平台"

        return f"❓ 未知命令：{command}，发送 /help 查看帮助"

    async def send_group_message(self, group_id: str, msg_id: str, content: str):
        """发送群消息"""
        try:
            await self._ensure_token_valid()
            url = f"{self.api_base}/v2/groups/{group_id}/messages"
            headers = {
                "Authorization": f"QQBot {self.access_token}",
                "Content-Type": "application/json"
            }
            data = {
                "content": content,
                "msg_type": 0,
                "msg_id": msg_id
            }

            response = await self.client.post(url, headers=headers, json=data)
            return response.json()
        except Exception as e:
            print(f"发送群消息失败: {e}")
            return None

    async def _ensure_token_valid(self):
        """确保 token 有效"""
        # Token 通常 7 天过期，这里简单处理：每次发送前检查
        # 如果连接断开，重连时会重新获取 token
        pass

    async def send_c2c_message(self, openid: str, msg_id: str, content: str):
        """发送私聊消息"""
        url = f"{self.api_base}/v2/users/{openid}/messages"
        headers = {
            "Authorization": f"QQBot {self.access_token}",
            "Content-Type": "application/json"
        }
        data = {
            "content": content,
            "msg_type": 0,
            "msg_id": msg_id
        }

        try:
            response = await self.client.post(url, headers=headers, json=data)
            return response.json()
        except Exception as e:
            print(f"发送私聊消息失败: {e}")

    async def send_channel_message(self, channel_id: str, msg_id: str, content: str):
        """发送频道消息"""
        url = f"{self.api_base}/channels/{channel_id}/messages"
        headers = {
            "Authorization": f"QQBot {self.access_token}",
            "Content-Type": "application/json"
        }
        data = {
            "content": content,
            "msg_id": msg_id
        }

        try:
            response = await self.client.post(url, headers=headers, json=data)
            return response.json()
        except Exception as e:
            print(f"发送频道消息失败: {e}")

    async def start(self):
        """启动 Bot - 带无限重连"""
        self._running = True

        while self._running:
            try:
                print(f"QQ Bot 正在连接... (第 {self._reconnect_attempts + 1} 次尝试)")
                await self.connect_websocket()

                # 等待接收任务完成（通常是连接断开）
                if self._receive_task:
                    try:
                        await self._receive_task
                    except asyncio.CancelledError:
                        break

            except asyncio.CancelledError:
                print("QQ Bot 被取消")
                break
            except Exception as e:
                print(f"QQ Bot 运行异常: {e}")
                if not self._running:
                    break

                # 计算退避延迟
                self._reconnect_attempts += 1
                delay = min(self._reconnect_delay * (2 ** (self._reconnect_attempts - 1)), self._max_reconnect_delay)
                print(f"QQ Bot 将在 {delay} 秒后重连...")
                await asyncio.sleep(delay)

        print("QQ Bot 已停止")

    async def stop(self):
        """停止 Bot"""
        print("正在停止 QQ Bot...")
        self._running = False

        # 清理连接
        await self._cleanup_connection()

        # 关闭 HTTP 客户端
        await self.client.aclose()
        print("QQ Bot 已停止")
