"""大模型统一入口。

全项目只在这里构造 chat model：
- provider 按 `settings.llm_active_provider` 的优先级解析（DeepSeek 最高，其次 SiliconFlow）；
- 都没配置时抛 `MissingLLMConfigError`，由接口层转成「大模型暂不可用」；
- 离线演示/测试走 `services/llm.py` 的 Mock，不经过这里。

两个 provider 都是 OpenAI 兼容端点，所以统一用 `init_chat_model(..., model_provider="openai")`。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from backend.app.core.settings import Settings, get_settings


class MissingLLMConfigError(RuntimeError):
    """没有配置可用的大模型。"""


def _build(settings: Settings) -> Any:
    import httpx
    from langchain.chat_models import init_chat_model

    kwargs: dict[str, Any] = {}
    if not settings.llm_trust_env:
        # 本机代理变量常常不规范（例如 NO_PROXY 里带 [::1]），httpx 解析时
        # 会直接抛 InvalidURL。关掉 trust_env 走直连，与本项目 ASR/TTS 的处理一致。
        kwargs["http_client"] = httpx.Client(trust_env=False)
        kwargs["http_async_client"] = httpx.AsyncClient(trust_env=False)

    return init_chat_model(
        settings.llm_active_model,
        model_provider="openai",
        base_url=settings.llm_active_base_url,
        api_key=settings.llm_active_api_key,
        temperature=settings.llm_temperature,
        max_retries=2,
        timeout=settings.llm_timeout_seconds,
        **kwargs,
    )


@lru_cache(maxsize=1)
def get_chat_model() -> Any:
    """返回 LangChain chat model；未配置时抛 MissingLLMConfigError。"""
    settings = get_settings()
    if not settings.llm_configured:
        raise MissingLLMConfigError(
            "当前未启用大模型：请在项目根目录 .env 中配置 DEEPSEEK_API_KEY"
            "（最高优先级），或作为备用的 SILICONFLOW_API_KEY，然后重启进程"
        )
    return _build(settings)
