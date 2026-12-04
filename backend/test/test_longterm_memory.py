"""跨会话长期记忆测试：接口、服务、工具、prompt 注入。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.agent.context import AgentContext, use_agent_context
from backend.app.db.base import get_session_factory
from backend.app.db.models import User
from backend.app.services.memory import MemoryService
from backend.tools import TOOLS_CHAT, remember_memory, search_memory


def test_memory_tools_registered():
    names = {item.name for item in TOOLS_CHAT}
    assert {"remember_memory", "search_memory"} <= names


def test_memory_api_roundtrip(client: TestClient, account: dict):
    headers = account["headers"]

    first = client.post(
        "/api/v1/memories",
        json={"content": "孩子对吹风机的声音特别敏感", "kind": "fact"},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    memory = first.json()
    assert memory["source"] == "user"

    # 同一条内容重复添加 → 去重，不新增
    again = client.post(
        "/api/v1/memories",
        json={"content": "孩子对吹风机的声音特别敏感", "kind": "fact"},
        headers=headers,
    )
    assert again.status_code == 201
    assert again.json()["id"] == memory["id"]

    listed = client.get("/api/v1/memories", headers=headers).json()
    assert any(item["id"] == memory["id"] for item in listed)

    deleted = client.delete(f"/api/v1/memories/{memory['id']}", headers=headers)
    assert deleted.status_code == 200
    remaining = client.get("/api/v1/memories", headers=headers).json()
    assert all(item["id"] != memory["id"] for item in remaining)

    assert client.delete(f"/api/v1/memories/{memory['id']}", headers=headers).status_code == 404


def test_memory_is_per_user(client: TestClient, account: dict):
    client.post(
        "/api/v1/memories",
        json={"content": "只属于第一个用户", "kind": "fact"},
        headers=account["headers"],
    )
    other = client.post(
        "/api/v1/auth/register",
        json={"username": "memory_other_user", "password": "secret123", "display_name": "另一位家长"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    listed = client.get("/api/v1/memories", headers=other_headers).json()
    assert all("只属于第一个用户" not in item["content"] for item in listed)


@pytest.mark.asyncio
async def test_tools_write_and_read_for_current_user(client: TestClient, account: dict):
    async with get_session_factory()() as db:
        user = await db.scalar(select(User).where(User.username == account["user"]["username"]))
        assert user is not None
        with use_agent_context(AgentContext(db=db, user=user, user_id=user.id)):
            written = await remember_memory.ainvoke(
                {"content": "回答尽量简短，先给结论", "kind": "preference"}
            )
            assert "已记住（偏好）" in written

            found = await search_memory.ainvoke({"query": "简短"})
            assert "回答尽量简短" in found

            duplicate = await remember_memory.ainvoke({"content": "回答尽量简短，先给结论"})
            assert "已经记过" in duplicate
        await db.commit()


@pytest.mark.asyncio
async def test_prompt_block_formats_memories(client: TestClient, account: dict):
    async with get_session_factory()() as db:
        user = await db.scalar(select(User).where(User.username == account["user"]["username"]))
        service = MemoryService()
        await service.remember(db, user, "我们在郑州，只有周末有空", kind="fact")
        await service.remember(db, user, "不要一次性给太多步骤", kind="preference")
        await db.flush()

        block = await service.prompt_block(db, user, query="步骤", limit=5)

    assert "关于这位家长的长期记忆" in block
    assert "不要一次性给太多步骤" in block
    assert "[偏好]" in block


@pytest.mark.asyncio
async def test_prompt_block_always_includes_preferences(client: TestClient, account: dict):
    """偏好是长期约束：问题完全不相关也要带上。"""
    async with get_session_factory()() as db:
        user = await db.scalar(select(User).where(User.username == account["user"]["username"]))
        service = MemoryService()
        await service.remember(db, user, "回答一律先给结论", kind="preference")
        await service.remember(db, user, "孩子喜欢蓝色拼图", kind="fact")
        await db.flush()

        block = await service.prompt_block(db, user, query="今天天气怎么样", limit=5)

    assert "回答一律先给结论" in block


@pytest.mark.asyncio
async def test_runner_injects_memory_as_system_message(monkeypatch):
    """长期记忆以固定 id 的 SystemMessage 注入，同 id 会被替换而不是累积。"""
    from types import SimpleNamespace

    from langchain_core.messages import AIMessage, SystemMessage

    from backend.app.agent import runner
    from backend.app.core.settings import Settings

    captured: dict = {}

    class _Agent:
        async def aget_state(self, config):
            return SimpleNamespace(values={"messages": []})

        async def ainvoke(self, payload, config=None):
            captured["messages"] = payload["messages"]
            captured["config"] = config
            return {"messages": [AIMessage(content="好的")]}

    async def _get_agent():
        return _Agent()

    monkeypatch.setattr(runner, "aget_agent", _get_agent)
    monkeypatch.setattr(runner, "get_settings", lambda: Settings(checkpoint_enabled=False))

    result = await runner.async_run_agent("孩子不肯睡", memory_block="- [偏好] 回答尽量简短")

    first = captured["messages"][0]
    assert isinstance(first, SystemMessage)
    assert first.id == runner.MEMORY_MESSAGE_ID
    assert "回答尽量简短" in first.content
    assert result.answer == "好的"


@pytest.mark.asyncio
async def test_mock_qa_mentions_memory():
    """离线 Mock 也要把长期记忆说出来，否则「记住了」在演示里完全不可见。"""
    from backend.app.services.llm import MockLLM

    response = await MockLLM().chat(
        [],
        task="qa",
        context={
            "question": "孩子睡前很兴奋怎么办",
            "snippets": [],
            "memory_block": "- [偏好] 回答尽量简短\n- [事实] 孩子怕吹风机声音",
        },
    )
    assert "我记得你之前提到过" in response.text
    assert "回答尽量简短" in response.text
    assert "怕吹风机" in response.text
