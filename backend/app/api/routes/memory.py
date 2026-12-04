"""长期记忆接口：让家长能看、能加、能删。

儿童相关的长期记忆必须可撤回——这是隐私底线，所以不只有模型写入，
还提供列表与删除，家长随时可以清掉记错的内容。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.api.deps import CurrentUser, DbSession, ServicesDep
from backend.app.schemas.common import MessageResponse
from backend.app.schemas.memory import MemoryCreate, MemoryOut

router = APIRouter(prefix="/memories", tags=["长期记忆"])


@router.get("", response_model=list[MemoryOut], summary="列出我的长期记忆")
async def list_memories(db: DbSession, user: CurrentUser, services: ServicesDep):
    return await services.memory.list(db, user, limit=100)


@router.post("", response_model=MemoryOut, status_code=201, summary="手动添加一条记忆")
async def create_memory(
    payload: MemoryCreate, db: DbSession, user: CurrentUser, services: ServicesDep
):
    row, _created = await services.memory.remember(
        db,
        user,
        payload.content,
        kind=payload.kind,
        source="user",
        importance=payload.importance,
    )
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/{memory_id}", response_model=MessageResponse, summary="删除一条记忆")
async def delete_memory(memory_id: int, db: DbSession, user: CurrentUser, services: ServicesDep):
    removed = await services.memory.forget(db, user, memory_id)
    if not removed:
        raise HTTPException(status_code=404, detail="记忆不存在")
    await db.commit()
    return MessageResponse(message="已删除")
