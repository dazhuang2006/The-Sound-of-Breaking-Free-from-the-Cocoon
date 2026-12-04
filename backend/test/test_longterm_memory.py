"""跨会话长期记忆测试：接口、服务、工具、prompt 注入。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.agent import build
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


def test_system_prompt_injects_memory_block():
    with use_agent_context(AgentContext(memory_block="- [偏好] 回答简短")):
        prompt = build.system_prompt_with_memory()
    assert "回答简短" in prompt
    assert "破茧之声" in prompt

    # 没有上下文时退回基础人设，不报错
    assert build.system_prompt_with_memory() == build.CHAT_SYSTEM_PROMPT
