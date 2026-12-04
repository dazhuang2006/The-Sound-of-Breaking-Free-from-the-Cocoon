"""知识库检索工具。

只读：查不到就说查不到，绝不编造。失败一律返回「暂不可用：…」文本而不是抛异常，
模型看得到这句话，能自己决定怎么向家长解释。
"""

from __future__ import annotations

from langchain_core.tools import tool

from backend.app.agent.context import MissingAgentContextError, current_agent_context
from backend.app.core.logging import get_logger

logger = get_logger(__name__)


@tool(parse_docstring=True)
async def search_knowledge(query: str, top_k: int = 4) -> str:
    """检索居家康复知识库（KB-01…KB-20），返回最相关的知识块摘录与出处。

    什么时候用：家长问「怎么办」「有没有办法」「该不该」这类需要事实依据的问题时，
    先查一次，再基于检索结果回答；引用时用返回的《标题·小节》。

    Args:
        query: 检索关键词或家长原问题，中文自然语言即可。
        top_k: 返回条数，1～6，默认 4。
    """
    try:
        ctx = current_agent_context()
    except MissingAgentContextError:
        return "暂不可用：当前不在对话请求里，拿不到知识库。"

    kb = getattr(ctx.services, "kb", None) if ctx.services is not None else None
    if kb is None:
        return "暂不可用：知识库还没初始化完成。"

    try:
        hits = await kb.search(query, top_k=max(1, min(int(top_k), 6)))
    except Exception as exc:  # noqa: BLE001 - 工具边界，任何异常都转成文本
        logger.warning("知识库检索失败: %s", exc)
        return f"暂不可用：知识库检索失败（{type(exc).__name__}）。"

    if not hits:
        return "知识库里没有找到相关内容。不要编造答案，可以请家长补充细节，或建议就医。"

    # 把命中回填到上下文，节点据此生成引用（模型看不到这一步）
    bucket = ctx.collected.setdefault("hits", [])
    bucket.extend(hits)
    if len(bucket) > 16:
        del bucket[:-16]

    blocks: list[str] = []
    for index, hit in enumerate(hits, start=1):
        chunk = hit.chunk
        label = f"《{chunk.title}》"
        if chunk.section:
            label += f"·{chunk.section}"
        blocks.append(f"[{index}] {label}（相关度 {hit.score:.2f}）\n{chunk.content}")
    return "\n\n".join(blocks)
