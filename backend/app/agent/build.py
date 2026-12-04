"""答疑 Agent 装配。

- `create_agent(model, TOOLS_CHAT, system_prompt=SYSTEM_PROMPT, checkpointer, middleware)`；
- `aget_agent()`：带 AsyncSqliteSaver（thread_id = 会话 id）。
"""

from __future__ import annotations

from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
)
from langgraph.graph.state import CompiledStateGraph

from backend.app.agent.prompts import SYSTEM_PROMPT
from backend.app.agent.store.persistence import get_async_checkpointer
from backend.app.core.llm import get_chat_model
from backend.app.core.settings import get_settings
from backend.tools import TOOLS_CHAT


def build_context_middleware(settings: Any) -> ContextEditingMiddleware:
    """上下文管理：输入 token 超过阈值时，清理较旧的工具结果。

    `clear_tool_inputs=False`：参数占用远小于结果，留着有助于理解来龙去脉。
    """
    return ContextEditingMiddleware(
        edits=[
            ClearToolUsesEdit(
                trigger=settings.agent_context_trigger_tokens,
                keep=settings.agent_context_keep_tool_results,
                clear_tool_inputs=False,
                placeholder=settings.agent_context_placeholder,
            )
        ],
        token_count_method="approximate",
    )


def _middleware(settings: Any) -> list[Any]:
    return [
        # 熔断：单轮里模型 / 工具调用次数上限
        ModelCallLimitMiddleware(run_limit=settings.agent_max_model_calls),
        ToolCallLimitMiddleware(run_limit=settings.agent_max_tool_calls),
        # 上下文：历史太长时压缩旧工具结果
        build_context_middleware(settings),
    ]


def _create(checkpointer: Any) -> CompiledStateGraph:
    settings = get_settings()
    return create_agent(
        model=get_chat_model(),
        tools=list(TOOLS_CHAT),
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
        middleware=_middleware(settings),
    )


_async_agents: dict[str, CompiledStateGraph] = {}


async def aget_agent() -> CompiledStateGraph:
    """异步 Agent：带 AsyncSqliteSaver，thread_id = 会话 id。"""
    if "current" in _async_agents:
        return _async_agents["current"]

    settings = get_settings()
    checkpointer = await get_async_checkpointer() if settings.checkpoint_enabled else None
    _async_agents["current"] = _create(checkpointer)
    return _async_agents["current"]
