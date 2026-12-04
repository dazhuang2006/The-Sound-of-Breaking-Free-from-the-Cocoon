"""会话记忆（checkpointer）与上下文管理测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from langchain.agents.middleware import ContextEditingMiddleware
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from backend.app.agent import build, runner
from backend.app.agent.store import persistence
from backend.app.core.settings import Settings


def _settings(tmp_path, **overrides) -> Settings:
    values = {"checkpoint_db_path": tmp_path / "checkpoints.sqlite3", **overrides}
    return Settings(**values)


def test_context_middleware_uses_settings():
    settings = Settings(agent_context_trigger_tokens=1234, agent_context_keep_tool_results=2)
    middleware = build.build_context_middleware(settings)
    assert isinstance(middleware, ContextEditingMiddleware)
    edit = middleware.edits[0]
    assert edit.trigger == 1234
    assert edit.keep == 2


@pytest.mark.asyncio
async def test_checkpointer_keeps_thread_state(tmp_path, monkeypatch):
    settings = _settings(tmp_path, checkpoint_enabled=True)
    monkeypatch.setattr(persistence, "get_settings", lambda: settings)
    await persistence.close_async_checkpointer()

    saver = await persistence.get_async_checkpointer()
    assert settings.checkpoint_db_path.exists()

    class State(dict):
        pass

    def inc(state: dict) -> dict:
        return {"n": state.get("n", 0) + 1}

    graph = StateGraph(dict)
    graph.add_node("inc", inc)
    graph.add_edge(START, "inc")
    graph.add_edge("inc", END)
    app = graph.compile(checkpointer=saver)

    config = {"configurable": {"thread_id": "session-1"}}
    await app.ainvoke({"n": 0}, config=config)
    out = await app.ainvoke({"n": 100}, config=config)

    assert out["n"] == 101, "同一 thread 的第二次调用应看到前一次的状态"
    snapshot = await app.aget_state(config)
    assert snapshot.values["n"] == 101

    await persistence.close_async_checkpointer()


@pytest.mark.asyncio
async def test_agent_remembers_within_thread(tmp_path, monkeypatch):
    """用假模型验证 create_agent + checkpointer：两轮之间消息会累积。"""
    settings = _settings(tmp_path, checkpoint_enabled=True)
    monkeypatch.setattr(persistence, "get_settings", lambda: settings)
    await persistence.close_async_checkpointer()
    saver = await persistence.get_async_checkpointer()

    from langchain.agents import create_agent

    model = FakeMessagesListChatModel(responses=[AIMessage(content="第一轮"), AIMessage(content="第二轮")])
    agent = create_agent(model=model, tools=[], checkpointer=saver)
    config = {"configurable": {"thread_id": "s-42"}}

    await agent.ainvoke({"messages": [{"role": "user", "content": "你好"}]}, config=config)
    state = await agent.ainvoke({"messages": [{"role": "user", "content": "再来"}]}, config=config)

    assert len(state["messages"]) == 4, "两轮 user + assistant 都应保留"
    await persistence.close_async_checkpointer()


class _StubAgent:
    def __init__(self) -> None:
        self.calls: list[tuple[dict, dict | None]] = []

    async def aget_state(self, config):
        return SimpleNamespace(values={"messages": []})

    async def ainvoke(self, payload, config=None):
        self.calls.append((payload, config))
        return {"messages": [*payload["messages"], AIMessage(content="好的")]}


@pytest.mark.asyncio
async def test_runner_passes_thread_id_and_skips_history(monkeypatch):
    agent = _StubAgent()
    settings = Settings(checkpoint_enabled=True, deepseek_api_key="")

    async def _get_agent():
        return agent

    monkeypatch.setattr(runner, "aget_chat_agent", _get_agent)
    monkeypatch.setattr(runner, "get_settings", lambda: settings)

    result = await runner.run_chat_agent(
        "孩子不肯睡",
        [{"role": "user", "content": "上一句"}, {"role": "assistant", "content": "上一答"}],
        thread_id="s-7",
    )

    payload, config = agent.calls[0]
    assert config == {"configurable": {"thread_id": "s-7"}}
    assert len(payload["messages"]) == 1, "有记忆时只传新消息，不重复传历史"
    assert result.thread_id == "s-7"
    assert result.answer == "好的"


@pytest.mark.asyncio
async def test_runner_falls_back_to_history_without_memory(monkeypatch):
    agent = _StubAgent()
    settings = Settings(checkpoint_enabled=False)

    async def _get_agent():
        return agent

    monkeypatch.setattr(runner, "aget_chat_agent", _get_agent)
    monkeypatch.setattr(runner, "get_settings", lambda: settings)

    await runner.run_chat_agent(
        "孩子不肯睡",
        [{"role": "user", "content": "上一句"}],
        thread_id="s-8",
    )

    payload, config = agent.calls[0]
    assert config is None
    assert [item["content"] for item in payload["messages"]] == ["上一句", "孩子不肯睡"]
