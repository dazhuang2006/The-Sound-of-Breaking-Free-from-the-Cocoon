"""对话接口。"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from backend.app.api.deps import CurrentUser, DbSession, ServicesDep
from backend.app.core.logging import get_logger
from backend.app.db.models import ChatMessage, ChatSession
from backend.app.schemas.chat import ChatRequest, ChatResponse, MessageOut, SessionDetail, SessionOut
from backend.app.schemas.common import MessageResponse
from backend.app.services.chat import chat_service

router = APIRouter(prefix="/chat", tags=["对话"])
logger = get_logger(__name__)


def _sse(event: str, data: dict[str, Any]) -> str:
    """Encode one SSE frame; JSON escaping keeps multiline answers on one data line."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest, db: DbSession, user: CurrentUser, services: ServicesDep
) -> ChatResponse:
    try:
        return await chat_service.handle(
            db,
            user,
            services,
            message=payload.message,
            session_id=payload.session_id,
            child_id=payload.child_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest, db: DbSession, user: CurrentUser, services: ServicesDep
) -> StreamingResponse:
    """SSE chat: immediate status/heartbeats, then the answer as text deltas.

    The graph still needs to finish before the first text delta, so heartbeats
    are what keep the browser and Nginx from treating a slow model as a timeout.
    """

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("status", {"message": "正在检索知识库并生成回答…"})
        task = asyncio.create_task(
            chat_service.handle(
                db,
                user,
                services,
                message=payload.message,
                session_id=payload.session_id,
                child_id=payload.child_id,
            )
        )
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=2.0)
                if done:
                    break
                yield _sse("heartbeat", {"message": "仍在生成，请稍候…"})
        except asyncio.CancelledError:
            task.cancel()
            raise

        try:
            response = await task
        except LookupError as exc:
            yield _sse("error", {"detail": str(exc), "status": 404})
            return
        except PermissionError as exc:
            yield _sse("error", {"detail": str(exc), "status": 403})
            return
        except Exception:
            logger.exception("流式对话生成失败")
            yield _sse("error", {"detail": "生成失败，请稍后重试", "status": 500})
            return

        data = response.model_dump(mode="json")
        reply = str(data.pop("reply", "") or "")
        yield _sse("meta", data)
        for start in range(0, len(reply), 16):
            yield _sse("delta", {"text": reply[start : start + 16]})
            await asyncio.sleep(0.018)
        yield _sse("done", {"ok": True})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(db: DbSession, user: CurrentUser) -> list[SessionOut]:
    rows = await db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
    )
    return [SessionOut.model_validate(row) for row in rows]


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session(session_id: str, db: DbSession, user: CurrentUser) -> SessionDetail:
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    messages = await db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.asc())
        .limit(300)
    )
    detail = SessionDetail(
        id=session.id,
        title=session.title,
        mode=session.mode,
        child_id=session.child_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[MessageOut.model_validate(item) for item in messages],
    )
    return detail


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def delete_session(
    session_id: str, db: DbSession, user: CurrentUser, services: ServicesDep
) -> MessageResponse:
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    await db.delete(session)
    await services.cache.delete(f"pojian:session:{session_id}:recent")
    return MessageResponse(message="会话已删除")


@router.get("/intents", response_model=list[str], include_in_schema=False)
async def intents() -> list[str]:
    return ["qa", "training_start", "training_turn", "training_end", "followup_record", "followup_summary", "chat", "safety"]
