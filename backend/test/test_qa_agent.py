"""答疑链路分派测试：mock / deepseek 有 key / deepseek 无 key 三种状态。"""

from __future__ import annotations

from typing import Any

import pytest

from backend.app.agent.context import AgentContext, use_agent_context
from backend.app.agent.graphs import main_graph
from backend.app.agent.graphs.nodes import qa
from backend.app.core.settings import Settings


class _Services:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def test_build_qa_node_uses_subgraph_for_mock(monkeypatch):
    monkeypatch.setattr(main_graph, "get_settings", lambda: Settings(llm_provider="mock"))
    node = main_graph.build_qa_node()
    assert hasattr(node, "ainvoke")  # 编译后的子图


def test_build_qa_node_uses_subgraph_for_auto_without_key(monkeypatch):
    monkeypatch.setattr(
        main_graph,
        "get_settings",
        lambda: Settings(llm_provider="auto", deepseek_api_key="", siliconflow_api_key=""),
    )
    node = main_graph.build_qa_node()
    assert hasattr(node, "ainvoke")


def test_build_qa_node_unavailable_when_key_missing(monkeypatch):
    monkeypatch.setattr(
        main_graph, "get_settings", lambda: Settings(llm_provider="deepseek", deepseek_api_key="")
    )
    assert main_graph.build_qa_node() is qa.qa_unavailable


def test_build_qa_node_uses_agent_when_configured(monkeypatch):
    monkeypatch.setattr(
        main_graph,
        "get_settings",
        lambda: Settings(llm_provider="deepseek", deepseek_api_key="sk-test"),
    )
    assert main_graph.build_qa_node() is qa.qa_agent


@pytest.mark.asyncio
async def test_unavailable_node_answers_honestly():
    settings = Settings(llm_provider="deepseek", deepseek_api_key="")
    config: dict[str, Any] = {
        "configurable": {"services": _Services(settings), "db": None, "user": None}
    }
    result = await qa.qa_unavailable({"user_message": "孩子不肯睡觉怎么办"}, config)

    assert "大模型暂不可用" in result["answer"]
    assert "DEEPSEEK_API_KEY" in result["answer"]
    assert "仅供居家辅助参考" in result["answer"]
    assert result["citations"] == []
    assert result["meta"]["mocked"] is False
    assert result["meta"]["agent_trace"][0]["node"] == "agent_unavailable"


@pytest.mark.asyncio
async def test_search_tool_records_hits_for_citations():
    from backend.app.services.rag.vectorstore import KnowledgeChunk, SearchHit
    from backend.tools import search_knowledge

    class _KB:
        async def search(self, query: str, top_k: int | None = None) -> list[SearchHit]:
            chunk = KnowledgeChunk(
                id="c1",
                doc_id="d1",
                title="睡眠与作息",
                source="KB-10",
                section="睡前流程",
                content="固定流程：洗漱—关灯—晚安。",
            )
            return [SearchHit(chunk=chunk, vector_score=0.9, score=0.9)]

    class _S:
        kb = _KB()

    ctx = AgentContext(services=_S(), user_id=1)
    with use_agent_context(ctx):
        await search_knowledge.ainvoke({"query": "睡前"})

    hits = ctx.collected.get("hits") or []
    assert len(hits) == 1
    assert hits[0].chunk.title == "睡眠与作息"
