"""阿里云百炼客户端"""
import httpx
from typing import List, Dict, Optional, AsyncGenerator
import json


class AliyunClient:
    """阿里云百炼 API 客户端"""

    def __init__(self, api_key: str, model: str = "qwen-plus", base_url: str = None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url or "https://dashscope.aliyuncs.com/api/v1"
        self.client = httpx.AsyncClient(timeout=120.0)

    async def chat(
        self,
        messages: List[Dict[str, str]],
        stream: bool = False,
        max_tokens: int = 2000,
        temperature: float = 0.7
    ) -> str:
        """非流式对话"""
        response = await self.client.post(
            f"{self.base_url}/services/aigc/text-generation/generation",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": self.model,
                "input": {"messages": messages},
                "parameters": {
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "result_format": "message"
                }
            }
        )

        response.raise_for_status()
        data = response.json()

        if "output" in data and "choices" in data["output"]:
            return data["output"]["choices"][0]["message"]["content"]

        return "抱歉，我暂时无法回答这个问题。"

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 2000,
        temperature: float = 0.7
    ) -> AsyncGenerator[str, None]:
        """流式对话"""
        response = await self.client.post(
            f"{self.base_url}/services/aigc/text-generation/generation",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": self.model,
                "input": {"messages": messages},
                "parameters": {
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "result_format": "message",
                    "incremental_output": True
                }
            }
        )

        response.raise_for_status()
        data = response.json()

        if "output" in data and "choices" in data["output"]:
            content = data["output"]["choices"][0]["message"]["content"]
            # 模拟流式输出
            for char in content:
                yield char

    async def close(self):
        """关闭客户端"""
        await self.client.aclose()


class ConversationManager:
    """对话管理器 - 管理多轮对话上下文"""

    def __init__(self, system_prompt: str = None, max_history: int = 10):
        self.system_prompt = system_prompt or "你是一个有帮助的 AI 助手。"
        self.max_history = max_history
        self.conversations: Dict[str, List[Dict]] = {}

    def get_or_create(self, user_id: str) -> List[Dict]:
        """获取或创建对话历史"""
        if user_id not in self.conversations:
            self.conversations[user_id] = [
                {"role": "system", "content": self.system_prompt}
            ]
        return self.conversations[user_id]

    def add_message(self, user_id: str, role: str, content: str):
        """添加消息"""
        history = self.get_or_create(user_id)
        history.append({"role": role, "content": content})

        # 保持历史记录在限制内
        if len(history) > self.max_history + 1:  # +1 是系统提示
            history = [history[0]] + history[-(self.max_history):]
            self.conversations[user_id] = history

    def clear(self, user_id: str):
        """清空对话历史"""
        if user_id in self.conversations:
            del self.conversations[user_id]

    def get_context(self, user_id: str) -> List[Dict]:
        """获取对话上下文"""
        return self.get_or_create(user_id).copy()
