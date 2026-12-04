"""长期记忆工具：把值得记住的事写下来 / 从记忆里找回来。

记忆按用户挂钩（`UserMemory.user_id`），换会话、重启都还在；
这里只负责模型可见的两个动作，读写本身在 `services/memory.py`。
"""

from __future__ import annotations

from langchain_core.tools import tool

from backend.app.agent.context import MissingAgentContextError, current_agent_context
from backend.app.core.logging import get_logger
from backend.app.services.memory import KIND_LABELS, memory_service

logger = get_logger(__name__)


@tool(parse_docstring=True)
async def remember_memory(content: str, kind: str = "fact") -> str:
    """把值得长期记住的信息写进这位家长的记忆（跨会话有效）。

    什么时候用：家长明确说"记住…"，或者透露了稳定的偏好 / 孩子特征 / 长期关注点，
    例如"回答简短点""孩子对吹风机的声音特别敏感""我们在郑州，只有周末有空"。
    不要记一次性信息（今天几点睡、这顿吃了什么）。

    Args:
        content: 一句话事实，尽量用家长原话，不超过 200 字。
        kind: preference（偏好）/ fact（事实）/ concern（关注点）/ goal（目标）。
    """
    try:
        ctx = current_agent_context()
    except MissingAgentContextError:
        return "暂不可用：当前不在对话请求里，无法写入记忆。"
    if ctx.db is None or ctx.user is None:
        return "暂不可用：缺少数据库会话，这次不记了。"

    kind = kind if kind in KIND_LABELS else "fact"
    try:
        row, created = await memory_service.remember(
            ctx.db,
            ctx.user,
            content,
            kind=kind,
            child_id=ctx.child_id,
            source="agent",
        )
    except Exception as exc:  # noqa: BLE001 - 工具边界
        logger.warning("长期记忆写入失败: %s", exc)
        return f"暂不可用：记忆写入失败（{type(exc).__name__}）。"

    label = KIND_LABELS.get(row.kind, row.kind)
    return f"已记住（{label}）：{row.content}" if created else f"这条已经记过了：{row.content}"


@tool(parse_docstring=True)
async def search_memory(query: str) -> str:
    """从这位家长的长期记忆里找相关条目（跨会话有效）。

    什么时候用：需要确认家长以前提过的偏好或孩子情况，而当前记忆块里没有时。

    Args:
        query: 关键词，例如"睡眠""偏好""郑州"。
    """
    try:
        ctx = current_agent_context()
    except MissingAgentContextError:
        return "暂不可用：当前不在对话请求里，读不到记忆。"
    if ctx.db is None or ctx.user is None:
        return "暂不可用：缺少数据库会话，读不到记忆。"

    try:
        rows = await memory_service.search(ctx.db, ctx.user, query, limit=5)
    except Exception as exc:  # noqa: BLE001 - 工具边界
        logger.warning("长期记忆查询失败: %s", exc)
        return f"暂不可用：记忆查询失败（{type(exc).__name__}）。"

    if not rows:
        return "记忆里没有找到相关内容。"
    return "\n".join(
        f"- [{KIND_LABELS.get(row.kind, row.kind)}] {row.content}" for row in rows
    )
