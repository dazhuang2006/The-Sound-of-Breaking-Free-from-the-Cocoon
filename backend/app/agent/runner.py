"""答疑 Agent 执行器：跑一轮、统计调用次数、返回结构化结果。



会话记忆开启时（默认），只把"这一句新消息"交给 agent，历史由 checkpointer 按
thread_id（= 会话 id）累积；关闭时退回"整段历史随请求传入"。
长期记忆以固定 id 的 SystemMessage 注入，同 id 会被 `add_messages` 替换，不在会话里堆积。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, SystemMessage

from backend.app.agent.build import aget_agent
from backend.app.core.settings import get_settings

MEMORY_MESSAGE_ID = "soud-longterm-memory"


@dataclass(frozen=True)
class AgentRunResult:
    answer: str
    model_calls: int = 0
    tool_calls: int = 0
    tool_names: list[str] = field(default_factory=list)
    duration_ms: int = 0
    thread_id: str = ""


def _to_messages(
    question: str,
    history: list[dict[str, str]] | None,
    memory_block: str = "",
) -> list[Any]:
    messages: list[Any] = []
    if memory_block.strip():
        # 固定 id：checkpointer 里同一 id 的消息会被替换而不是追加
        messages.append(SystemMessage(content=memory_block, id=MEMORY_MESSAGE_ID))
    for item in history or []:
        role = str(item.get("role") or "")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question})
    return messages


def summarize_usage(messages: list[BaseMessage]) -> tuple[int, list[str]]:
    """统计模型调用次数与工具调用序列。"""
    model_calls = 0
    tool_names: list[str] = []
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        model_calls += 1
        for call in message.tool_calls or []:
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", "")
            if name:
                tool_names.append(str(name))
    return model_calls, tool_names


def _answer_of(messages: list[BaseMessage]) -> str:
    if not messages:
        return ""
    content = getattr(messages[-1], "content", "")
    return content if isinstance(content, str) else str(content)


async def _history_len(agent: Any, config: dict[str, Any] | None) -> int:
    """这一轮开始前，会话里已有的消息条数；新会话返回 0。"""
    if config is None:
        return 0
    try:
        snapshot = await agent.aget_state(config)
    except Exception:  # noqa: BLE001 - 没有 checkpointer / 新线程都会走到这里
        return 0
    values = getattr(snapshot, "values", None) or {}
    return len(values.get("messages", []) or [])


async def async_run_agent(
    question: str,
    history: list[dict[str, str]] | None = None,
    *,
    thread_id: str | None = None,
    memory_block: str = "",
) -> AgentRunResult:
    """执行一轮答疑；模型未配置时抛 MissingLLMConfigError（由节点转成提示）。"""
    settings = get_settings()
    agent = await aget_agent()

    memory_on = bool(settings.checkpoint_enabled)
    tid = thread_id or uuid.uuid4().hex
    # 熔断：agent 与 tools 交替执行，一步占两层；留一点余量给收尾
    config: dict[str, Any] = {"recursion_limit": settings.agent_max_model_calls * 2 + 2}
    if memory_on:
        config["configurable"] = {"thread_id": tid}

    start = await _history_len(agent, config)
    started = time.perf_counter()
    state = await agent.ainvoke(
        {"messages": _to_messages(question, None if memory_on else history, memory_block)},
        config=config,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)

    messages = list(state.get("messages") or [])
    new_messages = messages[start:] if start else messages
    model_calls, tool_names = summarize_usage(new_messages)
    return AgentRunResult(
        answer=_answer_of(messages).strip(),
        model_calls=model_calls,
        tool_calls=len(tool_names),
        tool_names=tool_names,
        duration_ms=duration_ms,
        thread_id=tid,
    )
