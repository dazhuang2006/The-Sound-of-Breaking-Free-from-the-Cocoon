"""工具层与大模型入口测试。"""

from __future__ import annotations

import pytest

from backend.app.agent.context import AgentContext, use_agent_context
from backend.app.core.settings import Settings
from backend.app.services.rag.vectorstore import KnowledgeChunk, SearchHit
from backend.tools import TOOLS_CHAT, check_safety, list_training_scenarios, search_knowledge
from backend.tools.child import get_child_profile, get_followup_context


class _FakeKB:
    async def search(self, query: str, top_k: int | None = None) -> list[SearchHit]:
        chunk = KnowledgeChunk(
            id="c1",
            doc_id="d1",
            title="睡眠与作息",
            source="KB-10",
            section="睡前流程",
            content="把睡前做成固定流程：洗漱—关灯—一句固定的晚安。",
        )
        return [SearchHit(chunk=chunk, vector_score=0.82, score=0.82)]


class _FakeServices:
    kb = _FakeKB()


def test_registry_exports_usable_tools():
    assert len(TOOLS_CHAT) >= 6
    names = {item.name for item in TOOLS_CHAT}
    assert {"search_knowledge", "check_safety", "list_training_scenarios"} <= names
    for item in TOOLS_CHAT:
        assert item.description and len(item.description) > 20, item.name


async def test_search_knowledge_without_context_says_unavailable():
    result = await search_knowledge.ainvoke({"query": "孩子不肯睡觉"})
    assert result.startswith("暂不可用")


async def test_search_knowledge_formats_hits():
    with use_agent_context(AgentContext(services=_FakeServices(), user_id=1)):
        result = await search_knowledge.ainvoke({"query": "孩子不肯睡觉"})
    assert "《睡眠与作息》" in result
    assert "睡前流程" in result
    assert "固定流程" in result


def test_check_safety_flags_emergency():
    result = check_safety.invoke({"text": "孩子刚才抽搐了，叫不醒"})
    assert "level=emergency" in result
    assert "120" in result


def test_check_safety_passes_normal_text():
    result = check_safety.invoke({"text": "孩子今天在公园玩得很开心"})
    assert "level=normal" in result


def test_list_training_scenarios_lists_keys():
    result = list_training_scenarios.invoke({})
    assert "thanks" in result
    assert "共" in result


def test_child_profile_and_followup_come_from_context():
    with use_agent_context(
        AgentContext(
            services=_FakeServices(),
            user_id=1,
            child_id=7,
            child_profile={"nickname": "宝宝", "age_desc": "4 岁 3 个月"},
            followup_context="近 7 天记录 3 条：睡眠 8 小时。",
        )
    ):
        profile = get_child_profile.invoke({})
        followup = get_followup_context.invoke({})
    assert "宝宝" in profile and "4 岁" in profile
    assert "睡眠 8 小时" in followup


def test_child_profile_without_context_is_graceful():
    assert get_child_profile.invoke({}).startswith("暂不可用")


def test_llm_configured_property():
    assert Settings(llm_provider="deepseek", deepseek_api_key="sk-test").llm_configured is True
    assert Settings(llm_provider="mock", deepseek_api_key="sk-test").llm_configured is False
    assert Settings(llm_provider="deepseek", deepseek_api_key="").llm_configured is False


def test_llm_provider_priority_deepseek_first():
    both = Settings(
        llm_provider="auto", deepseek_api_key="sk-deep", siliconflow_api_key="sk-flows"
    )
    assert both.llm_active_provider == "deepseek"
    assert both.llm_active_model == both.deepseek_model

    fallback = Settings(
        llm_provider="auto", deepseek_api_key="", siliconflow_api_key="sk-flows"
    )
    assert fallback.llm_active_provider == "siliconflow"
    assert fallback.llm_active_base_url == fallback.siliconflow_base_url

    offline = Settings(llm_provider="auto", deepseek_api_key="", siliconflow_api_key="")
    assert offline.llm_active_provider == "mock"
    assert offline.llm_configured is False
    assert offline.llm_active_model == "mock-template-v1"


def test_get_chat_model_raises_when_not_configured(monkeypatch):
    from backend.app.core import llm

    llm.get_chat_model.cache_clear()
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(llm_provider="mock", deepseek_api_key=""))
    with pytest.raises(llm.MissingLLMConfigError):
        llm.get_chat_model()
    llm.get_chat_model.cache_clear()
