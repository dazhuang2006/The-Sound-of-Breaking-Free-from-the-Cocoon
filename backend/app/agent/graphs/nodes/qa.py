"""答疑节点：一条链路三种状态。

- 配了可用模型（DeepSeek 优先，其次 SiliconFlow）→ 工具 Agent（LangGraph `build_chat_agent`）
- 显式指定 deepseek / siliconflow 但没 key → 直接回一句「大模型暂不可用」，不假装
- `LLM_PROVIDER=mock`（或 auto 且没有任何 key）→ 确定性自省子图（离线演示 / 测试）

安全拦截、训练、随访分支不在这里，它们仍然是规则驱动的确定性节点。
"""

from __future__ import annotations

import time
from typing import Any

from langchain_core.runnables import RunnableConfig

from backend.app.agent.context import AgentContext, use_agent_context
from backend.app.agent.graphs.nodes import nodes
from backend.app.agent.runner import async_run_agent
from backend.app.agent.state import AgentState
from backend.app.core.llm import MissingLLMConfigError
from backend.app.core.logging import get_logger
from backend.app.services.rag.knowledge import build_citations
from backend.app.services.safety import (
    CAUTION_BANNER,
    append_banner,
    ensure_disclaimer,
    review_output,
)

logger = get_logger(__name__)

UNAVAILABLE_TEMPLATE = (
    "大模型暂不可用：当前配置是 LLM_PROVIDER={provider}，但没有可用的模型凭据（{detail}）。\n\n"
    "优先级顺序是 DeepSeek → SiliconFlow：在项目根目录 `.env` 里补上 `DEEPSEEK_API_KEY`"
    "（或备用的 `SILICONFLOW_API_KEY`）后重启服务即可；"
    "如果只是本地演示，把 `LLM_PROVIDER` 改回 `mock` 就能继续用离线链路。\n\n"
    "仅供居家辅助参考，不构成医疗诊断与治疗方案。"
)


def _unavailable(state: AgentState, settings: Any, detail: str) -> dict[str, Any]:
    answer = UNAVAILABLE_TEMPLATE.format(provider=settings.llm_provider, detail=detail)
    trace = [{"node": "agent_unavailable", "detail": detail[:120]}]
    meta = {
        **nodes._empty_meta(),
        "llm_provider": settings.llm_active_provider,
        "llm_model": settings.llm_active_model,
        "latency_ms": 0,
        "agent_steps": len(trace),
        "agent_trace": trace,
    }
    return {"answer": answer, "citations": [], "meta": meta, "trace": trace}


async def qa_unavailable(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """没有可用模型时的兜底节点：说清楚原因，不编答案。"""
    services, _, _ = nodes._deps(config)
    settings = services.settings
    return _unavailable(state, settings, "DEEPSEEK_API_KEY 为空")


async def qa_agent(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """工具 Agent 答疑。"""
    services, db, user = nodes._deps(config)
    settings = services.settings
    started = time.monotonic()

    ctx = AgentContext(
        services=services,
        db=db,
        user=user,
        user_id=user.id,
        child_id=state.get("child_id"),
        child_profile=dict(state.get("child_profile") or {}),
        followup_context=state.get("followup_context") or "",
        memory_block=state.get("memory_block") or "",
    )

    try:
        with use_agent_context(ctx):
            result = await async_run_agent(
                state.get("user_message") or "",
                state.get("history") or [],
                thread_id=state.get("session_id") or None,
                memory_block=state.get("memory_block") or "",
            )
    except MissingLLMConfigError as exc:
        return _unavailable(state, settings, str(exc))
    except Exception as exc:  # noqa: BLE001 - 图节点边界，异常要转成可读回复
        logger.exception("答疑 Agent 执行失败")
        return _unavailable(state, settings, type(exc).__name__)

    hits = ctx.collected.get("hits") or []
    citations = build_citations(hits)
    answer = ensure_disclaimer(review_output(result.answer).text)
    if (state.get("safety") or {}).get("level") == "caution":
        answer = append_banner(answer, CAUTION_BANNER)
    if not answer.strip():
        return _unavailable(state, settings, "模型返回空内容")

    trace = [{"node": "agent_tool", "tool": name} for name in result.tool_names]
    trace.append({"node": "agent_answer", "chars": len(answer), "model_calls": result.model_calls})
    meta = {
        **nodes._empty_meta(),
        "llm_provider": settings.llm_active_provider,
        "llm_model": settings.llm_active_model,
        "latency_ms": int((time.monotonic() - started) * 1000),
        "retrieved": len(hits),
        "agent_steps": len(trace),
        "agent_trace": trace,
    }
    return {"answer": answer, "citations": citations, "meta": meta, "trace": trace}
