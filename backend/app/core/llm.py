"""大模型统一入口。

全项目只在这里构造 chat model（对齐 CodePilot AI 的 `core/llm.py`）：

- `get_chat_model()` 带缓存，业务代码不关心 key / base_url / 超时；
- 没配置真实模型时抛 `MissingLLMConfigError`，由 API 层转成一句明确的
  「大模型暂不可用」提示，而不是让业务代码到处判断 `if key`；
- 离线演示/测试仍走 `services/llm.py` 的 Mock，不经过这里。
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
        settings.deepseek_model,
        model_provider="openai",
        base_url=settings.deepseek_base_url,
        api_key=settings.deepseek_api_key,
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
            "当前未启用大模型：请在项目根目录 .env 中设置 "
            "LLM_PROVIDER=deepseek 与 DEEPSEEK_API_KEY 后重启进程"
        )
    return _build(settings)
