"""飞书 Bot 实现"""
import asyncio
import json
import hashlib
import base64
import hmac
from typing import Dict, Optional
import httpx


class FeishuBot:
    """飞书 Bot"""

    def __init__(self, config: Dict, ai_client, conversation_manager):
        self.app_id = config.get('app_id')
        self.app_secret = config.get('app_secret')
        self.encrypt_key = config.get('encrypt_key', '')
        self.verification_token = config.get('verification_token', '')
        self.ai_client = ai_client
        self.conversation = conversation_manager
        self.client = httpx.AsyncClient(timeout=30.0)
        self.access_token = None
        self.token_expire_time = 0

        # 重试配置
        self._max_retries = 3
        self._retry_delay = 2
        self._running = False

    async def _request_with_retry(self, method: str, url: str, **kwargs) -> httpx.Response:
        """带重试的 HTTP 请求"""
        for attempt in range(self._max_retries):
            try:
                response = await self.client.request(method, url, **kwargs)
                return response
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2 ** attempt)
                    print(f"飞书请求失败，{delay}秒后重试 ({attempt + 1}/{self._max_retries}): {e}")
                    await asyncio.sleep(delay)
                else:
                    raise
            except Exception as e:
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2 ** attempt)
                    print(f"飞书请求异常，{delay}秒后重试: {e}")
                    await asyncio.sleep(delay)
                else:
                    raise

    async def get_tenant_access_token(self) -> str:
        """获取 tenant_access_token - 带缓存和重试"""
        if self.access_token and asyncio.get_event_loop().time() < self.token_expire_time:
            return self.access_token

        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal/"
        headers = {"Content-Type": "application/json; charset=utf-8"}
        data = {
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }

        try:
            response = await self._request_with_retry('POST', url, headers=headers, json=data)
            result = response.json()

            if result.get("code") == 0:
                self.access_token = result["tenant_access_token"]
                self.token_expire_time = asyncio.get_event_loop().time() + result.get("expire", 7200) - 300
                print(f"飞书 tenant_access_token 已刷新")
                return self.access_token
            else:
                error_msg = result.get('msg', '未知错误')
                print(f"获取 tenant_access_token 失败: {error_msg}")
                raise Exception(f"获取 tenant_access_token 失败: {error_msg}")
        except Exception as e:
            print(f"获取 tenant_access_token 异常: {e}")
            raise

    def verify_signature(self, signature: str, timestamp: str, nonce: str, encrypt_key: str, body: str) -> bool:
        """验证飞书签名"""
        if not signature or not timestamp or not nonce:
            return False

        # 按字典序排序拼接
        to_sign = f"{timestamp}{nonce}{encrypt_key}{body}"
        signature_calc = hashlib.sha1(to_sign.encode()).hexdigest()
        return signature == signature_calc

    async def handle_message(self, data: Dict) -> Optional[str]:
        """处理飞书消息事件"""
        event_type = data.get('event', {}).get('type')

        if event_type == 'im.message.receive_v1':
            await self.handle_chat_message(data['event'])
            return None

        elif event_type == 'url_verification':
            # 配置验证
            challenge = data.get('challenge')
            return json.dumps({"challenge": challenge})

        return None

    async def handle_chat_message(self, event: Dict):
        """处理聊天消息"""
        message = event.get('message', {})
        sender = event.get('sender', {})

        message_type = message.get('message_type')
        content = json.loads(message.get('content', '{}'))
        msg_id = message.get('message_id')
        chat_id = message.get('chat_id')
        sender_open_id = sender.get('sender_id', {}).get('open_id', '')

        text = content.get('text', '')

        if not text:
            return

        # 处理命令
        if text.startswith('/'):
            reply = await self.handle_command(sender_open_id, text)
        else:
            # AI 回复
            self.conversation.add_message(sender_open_id, "user", text)
            messages = self.conversation.get_context(sender_open_id)
            reply = await self.ai_client.chat(messages)
            self.conversation.add_message(sender_open_id, "assistant", reply)

        # 发送回复
        await self.send_message(chat_id, reply, msg_id)

    async def handle_command(self, user_id: str, command: str) -> str:
        """处理命令"""
        cmd = command.lower().strip()

        if cmd == '/clear':
            self.conversation.clear(user_id)
            return "✅ 对话历史已清空"

        elif cmd == '/help':
            return """🤖 **可用命令：**
• /clear - 清空对话历史
• /help - 显示帮助
• /status - 查看当前对话状态
• /about - 关于 OpenClaw"""

        elif cmd == '/status':
            history = self.conversation.get_context(user_id)
            msg_count = len(history) - 1
            return f"📊 当前对话历史：**{msg_count}** 条消息"

        elif cmd == '/about':
            return "🦀 **OpenClaw** - 基于阿里云百炼的智能 Bot 平台\n\n支持多平台接入：微信、QQ、飞书"

        return f"❓ 未知命令：`{command}`\n发送 **/help** 查看帮助"

    async def send_message(self, chat_id: str, content: str, msg_id: str = None, retry: bool = True):
        """发送消息 - 带重试和 token 过期处理"""
        try:
            token = await self.get_tenant_access_token()
            url = "https://open.feishu.cn/open-apis/im/v1/messages"

            # 根据消息类型选择 API
            if msg_id:
                # 回复消息
                url = f"{url}/{msg_id}/reply"
            else:
                url = f"{url}?receive_id_type=chat_id"

            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }

            # 构建消息内容
            msg_content = json.dumps({
                "text": content
            })

            data = {
                "receive_id": chat_id,
                "content": msg_content,
                "msg_type": "text"
            }

            if retry:
                response = await self._request_with_retry('POST', url, headers=headers, json=data)
            else:
                response = await self.client.post(url, headers=headers, json=data)

            result = response.json()

            # 处理 token 过期（code 99991663 或 99991664）
            if result.get("code") in [99991663, 99991664]:
                print("飞书 token 过期，正在刷新...")
                self.access_token = None
                return await self.send_message(chat_id, content, msg_id, retry=False)

            if result.get("code") != 0:
                print(f"飞书发送消息失败: {result}")

            return result
        except Exception as e:
            print(f"飞书发送消息异常: {e}")
            return {"code": -1, "msg": str(e)}

    async def send_interactive_message(self, chat_id: str, title: str, content: str, buttons: list = None):
        """发送交互式卡片消息"""
        try:
            token = await self.get_tenant_access_token()
            url = "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id"

            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }

            # 构建卡片
            elements = [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": content
                    }
                }
            ]

            if buttons:
                elements.append({
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": btn["text"]},
                            "type": "primary",
                            "value": btn["value"]
                        }
                        for btn in buttons
                    ]
                })

            card = {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": "blue"
                },
                "elements": elements
            }

            data = {
                "receive_id": chat_id,
                "content": json.dumps(card),
                "msg_type": "interactive"
            }

            response = await self._request_with_retry('POST', url, headers=headers, json=data)
            return response.json()
        except Exception as e:
            print(f"发送飞书卡片消息失败: {e}")
            return {"code": -1, "msg": str(e)}

        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue"
            },
            "elements": elements
        }

        data = {
            "receive_id": chat_id,
            "content": json.dumps(card),
            "msg_type": "interactive"
        }

        response = await self.client.post(url, headers=headers, json=data)
        return response.json()

    async def upload_image(self, image_data: bytes) -> str:
        """上传图片获取 image_key"""
        try:
            token = await self.get_tenant_access_token()
            url = "https://open.feishu.cn/open-apis/im/v1/images"

            headers = {
                "Authorization": f"Bearer {token}"
            }

            files = {
                "image": ("image.png", image_data, "image/png")
            }

            data = {
                "image_type": "message"
            }

            response = await self._request_with_retry('POST', url, headers=headers, data=data, files=files)
            result = response.json()

            if result.get("code") == 0:
                return result.get("data", {}).get("image_key")
            else:
                raise Exception(f"上传图片失败: {result}")
        except Exception as e:
            print(f"上传图片异常: {e}")
            raise

    async def start(self):
        """启动 Bot - HTTP 模式不需要连接，但保持运行状态"""
        self._running = True
        print(f"飞书 Bot 已启动，AppID: {self.app_id}")
        print("请配置事件订阅接收飞书消息推送")

        # 预热 token
        try:
            await self.get_tenant_access_token()
            print("飞书 tenant_access_token 获取成功")
        except Exception as e:
            print(f"飞书 token 获取失败: {e}")

        # 保持运行 + 定期刷新 token
        while self._running:
            try:
                # 每 5 分钟检查一次 token
                await asyncio.sleep(300)
                if self._running:
                    try:
                        await self.get_tenant_access_token()
                    except Exception as e:
                        print(f"飞书 token 刷新失败: {e}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"飞书 Bot 运行异常: {e}")
                await asyncio.sleep(60)

        print("飞书 Bot 已停止")

    async def stop(self):
        """停止 Bot"""
        self._running = False
        await self.client.aclose()
        print("飞书 Bot 已停止")
