"""工具运行上下文。

对齐 CodePilot AI 的 `agent/workspace.py`：工具函数不接收 services / 用户 / 孩子档案
这些参数（模型看不到、也不该编），而是在一次请求开始时把上下文放进 ContextVar，
工具内部用 `current_agent_context()` 取。这样工具签名保持干净，模型只需关心业务参数。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any


class MissingAgentContextError(RuntimeError):
    """当前不在一次 agent 请求里。"""


@dataclass(frozen=True)
class AgentContext:
    """一次对话请求里，工具能拿到的全部运行时信息。"""

    services: Any = None
    db: Any = None
    user: Any = None
    user_id: int = 0
    child_id: int | None = None
    child_profile: dict[str, Any] = field(default_factory=dict)
    followup_context: str = ""
    # 跨会话长期记忆拼成的 system prompt 片段（由 chat_service 预先取好）
    memory_block: str = ""
    # 工具回填的证据（例如 search_knowledge 命中的 SearchHit），
    # 供节点在回答落库时生成引用，模型看不到这个字段。
    collected: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "child_id": self.child_id,
            "has_services": self.services is not None,
            "has_db": self.db is not None,
            "has_child_profile": bool(self.child_profile),
            "has_followup_context": bool(self.followup_context),
            "has_memory_block": bool(self.memory_block),
            "collected": sorted(self.collected),
        }


_current: ContextVar[AgentContext | None] = ContextVar("soud_agent_context", default=None)


def current_agent_context() -> AgentContext:
    """取当前请求的上下文；不在请求里时抛错，由工具转成一句提示。"""
    ctx = _current.get()
    if ctx is None:
        raise MissingAgentContextError("当前没有 agent 运行上下文")
    return ctx


@contextmanager
def use_agent_context(ctx: AgentContext) -> Iterator[AgentContext]:
    token = _current.set(ctx)
    try:
        yield ctx
    finally:
        _current.reset(token)
