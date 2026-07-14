"""LLM 路由层 —— LiteLLM 多 provider 抽象。

复制自 screen-copilot 并精简：
- 去掉 ask_with_image / ask_with_images（debrief 不需要 vision）
- 保留 ask_with_messages 流式输出
- 保留 update_config 运行时热切换
- 保留 dmxapi 中转商默认配置（中国用户友好）
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from types import ModuleType
from typing import AsyncIterator

from loguru import logger

from .model_catalog import validate_api_base


_LITELLM: ModuleType | None = None


def _get_litellm() -> ModuleType:
    """Load the large provider catalog only when the first model call starts."""
    global _LITELLM
    if _LITELLM is None:
        # The bundled cost map is pinned by uv.lock; avoid an unrelated
        # network request when the user starts a configured model call.
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        litellm.suppress_debug_info = True
        _LITELLM = litellm
    return _LITELLM


def _get_thinking_extra_body(model: str) -> dict | None:
    """SC_DISABLE_THINKING=1 时关掉 Gemini 默认 thinking（慢且不稳定）。"""
    if os.environ.get("SC_DISABLE_THINKING", "0") != "1":
        return None
    if "gemini" not in (model or "").lower():
        return None
    return {
        "google": {
            "thinking_config": {
                "include_thoughts": False,
                "thinking_budget": 0,
            }
        }
    }


@dataclass
class LLMConfig:
    model: str
    api_key: str | None = None
    api_base: str | None = None
    max_tokens: int = 2048
    temperature: float = 0.3

    @classmethod
    def from_env(cls, prefix: str = "") -> "LLMConfig":
        # 默认 DeepSeek V4 Pro — 跟 config.example.json 一致, 跟 debrief 实际生产用法一致.
        # 历史 fallback 是 gemini-2.5-pro, 但 debrief 已转 DeepSeek 官方, 这里跟着改.
        return cls(
            model=os.getenv(f"{prefix}MODEL", "deepseek/deepseek-v4-pro"),
            api_key=os.getenv(f"{prefix}API_KEY"),
            api_base=os.getenv(f"{prefix}API_BASE", "https://api.deepseek.com/v1"),
            max_tokens=int(os.getenv(f"{prefix}MAX_TOKENS", "4096")),
            temperature=float(os.getenv(f"{prefix}TEMPERATURE", "0.3")),
        )


class LLMRouter:
    def __init__(self, config: LLMConfig):
        self.config = config
        if not config.api_key:
            from loguru import logger
            logger.warning(
                "LLMRouter 初始化时 api_key 为空，模型任务会保持在待配置状态。"
                "请在设置中的模型链路或环境变量 API_KEY 里配置密钥。"
            )

    def update_config(self, new_config: LLMConfig) -> None:
        logger.info("LLMRouter 配置切换: model={} → {}", self.config.model, new_config.model)
        self.config = new_config

    async def ask_with_messages(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> AsyncIterator[str]:
        """流式 yield 增量文本。失败 raise 让 caller 处理重试。

        temperature / max_tokens 缺省走 self.config; 调用方有特殊需求时 (如 tagline
        需要更高 temp 避免 stream 提前结束) 可以单独覆盖.
        json_mode=True 时强制 LLM 出 JSON (DeepSeek/OpenAI 兼容的 response_format).
        """
        kwargs: dict = {
            "model": model or self.config.model,
            "messages": messages,
            "stream": True,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "timeout": float(os.environ.get("DEBRIEF_LLM_TIMEOUT", "60")),
        }
        if self.config.api_key:
            kwargs["api_key"] = self.config.api_key
        if self.config.api_base:
            kwargs["api_base"] = validate_api_base(self.config.api_base)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        extra = _get_thinking_extra_body(kwargs["model"])
        if extra:
            kwargs["extra_body"] = extra

        timeout_s = float(kwargs["timeout"])
        response = None
        try:
            litellm = _get_litellm()
            async with asyncio.timeout(timeout_s):
                response = await litellm.acompletion(**kwargs)
                async for chunk in response:
                    try:
                        delta = chunk.choices[0].delta.content
                    except (AttributeError, IndexError):
                        delta = None
                    if delta:
                        yield delta
        finally:
            close = getattr(response, "aclose", None)
            if callable(close):
                await close()
