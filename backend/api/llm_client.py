"""LLM API 客户端封装 — 支持 DeepSeek / 通义千问"""

from __future__ import annotations
import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
import httpx

# 自动加载 .env（确保从任何位置导入都能读到环境变量）
load_dotenv(Path(__file__).parent.parent / ".env")

# 从环境变量读取配置
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "deepseek").lower()

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com")

QWEN_API_KEY = os.getenv("QWEN_API_KEY", "")
QWEN_API_BASE = os.getenv("QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1")

# 模型映射
MODELS = {
    "deepseek": "deepseek-chat",
    "qwen": "qwen-plus",
}


def _get_config() -> tuple[str, str, str]:
    """返回 (api_key, api_base, model_name)"""
    if LLM_PROVIDER == "qwen":
        return QWEN_API_KEY, QWEN_API_BASE, MODELS["qwen"]
    # default deepseek
    return DEEPSEEK_API_KEY, DEEPSEEK_API_BASE, MODELS["deepseek"]


async def chat(
    messages: list[dict],
    system_prompt: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    response_format: Optional[dict] = None,
) -> str:
    """通用 LLM 对话接口"""
    api_key, api_base, model = _get_config()

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    body = {
        "model": model,
        "messages": [],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    if system_prompt:
        body["messages"].append({"role": "system", "content": system_prompt})
    body["messages"].extend(messages)

    if response_format:
        body["response_format"] = response_format

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{api_base}/chat/completions",
            headers=headers,
            json=body,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def check_connection() -> bool:
    """检查 LLM API 连接是否正常"""
    try:
        await chat(
            messages=[{"role": "user", "content": "回复'连接成功'四个字"}],
            max_tokens=20,
        )
        return True
    except Exception as e:
        print(f"[LLM] 连接失败: {e}")
        return False
