"""跨会话长期记忆：按用户挂钩，换会话、重启都还在。

和会话记忆（checkpoint）的分工：
- checkpoint：一次对话内的消息流，thread_id = 会话 id，聊完就留在那条会话里；
- user_memories：这个人长期有效的偏好 / 孩子特征 / 持续关注点，跨会话共享。

写入有两条路：模型在对话里调用 `remember_memory` 工具；用户也可以在「记忆」页手动加。
读取统一走 `prompt_block()`，被拼进每次对话的 system prompt 最前面。
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.models import User, UserMemory

KIND_LABELS = {
    "preference": "偏好",
    "fact": "事实",
    "concern": "关注点",
    "goal": "目标",
}
ALLOWED_KINDS = tuple(KIND_LABELS)
MAX_CONTENT = 200
_CJK = re.compile(r"[\u4e00-\u9fff]")


def normalize(content: str) -> str:
    return re.sub(r"\s+", " ", content or "").strip()[:MAX_CONTENT]


def _dedupe_key(user_id: int, content: str) -> str:
    return hashlib.sha1(f"{user_id}:{content.casefold()}".encode()).hexdigest()[:40]


def _tokens(query: str) -> list[str]:
    """把问题切成可用于 LIKE 的片段；中文额外切 2-gram 提升命中率。"""
    tokens: list[str] = []
    for part in re.split(r"[^\w\u4e00-\u9fff]+", query or ""):
        part = part.strip()
        if len(part) < 2:
            continue
        tokens.append(part)
        if len(part) > 4 and _CJK.search(part):
            tokens.extend(part[i : i + 2] for i in range(0, len(part) - 1, 2))
    return list(dict.fromkeys(tokens))[:6]


class MemoryService:
    """长期记忆的读写。所有查询都强制带 user_id，记忆天然按用户隔离。"""

    async def remember(
        self,
        db: AsyncSession,
        user: User,
        content: str,
        *,
        kind: str = "fact",
        child_id: int | None = None,
        source: str = "agent",
        importance: int = 3,
    ) -> tuple[UserMemory, bool]:
        """写一条记忆；内容重复时更新而不是新增。返回 (记录, 是否新建)。"""
        text = normalize(content)
        if not text:
            raise ValueError("记忆内容为空")
        kind = kind if kind in ALLOWED_KINDS else "fact"
        importance = max(1, min(int(importance), 5))
        key = _dedupe_key(user.id, text)

        row = await db.scalar(
            select(UserMemory).where(
                UserMemory.user_id == user.id, UserMemory.dedupe_key == key
            )
        )
        if row is not None:
            row.kind = kind
            row.importance = max(row.importance, importance)
            row.updated_at = datetime.now(UTC)
            await db.flush()
            return row, False

        row = UserMemory(
            user_id=user.id,
            child_id=child_id,
            kind=kind,
            content=text,
            source=source,
            importance=importance,
            dedupe_key=key,
        )
        db.add(row)
        await db.flush()
        return row, True

    async def list(self, db: AsyncSession, user: User, limit: int = 50) -> list[UserMemory]:
        stmt = (
            select(UserMemory)
            .where(UserMemory.user_id == user.id)
            .order_by(UserMemory.importance.desc(), UserMemory.updated_at.desc())
            .limit(limit)
        )
        return list((await db.scalars(stmt)).all())

    async def search(
        self,
        db: AsyncSession,
        user: User,
        query: str | None,
        limit: int = 5,
    ) -> list[UserMemory]:
        """关键词命中数优先，其次重要度，再其次更新时间；查不到才退回最近记忆。"""
        tokens = _tokens(query or "")
        if tokens:
            from sqlalchemy import or_

            stmt = (
                select(UserMemory)
                .where(
                    UserMemory.user_id == user.id,
                    or_(*[UserMemory.content.like(f"%{token}%") for token in tokens]),
                )
                .limit(30)
            )
            rows = list((await db.scalars(stmt)).all())
            if rows:
                def rank(row: UserMemory) -> tuple[int, int, float]:
                    matched = sum(1 for token in tokens if token in row.content)
                    stamp = row.updated_at.timestamp() if row.updated_at else 0.0
                    return (matched, row.importance, stamp)

                rows.sort(key=rank, reverse=True)
                return rows[:limit]
        stmt = (
            select(UserMemory)
            .where(UserMemory.user_id == user.id)
            .order_by(UserMemory.importance.desc(), UserMemory.updated_at.desc())
            .limit(limit)
        )
        return list((await db.scalars(stmt)).all())

    async def forget(self, db: AsyncSession, user: User, memory_id: int) -> bool:
        row = await db.get(UserMemory, memory_id)
        if row is None or row.user_id != user.id:
            return False
        await db.delete(row)
        await db.flush()
        return True

    async def touch(self, db: AsyncSession, rows: list[UserMemory]) -> None:
        """记录"这批记忆被用到过"，用于以后做衰减/排序。"""
        if not rows:
            return
        now = datetime.now(UTC)
        for row in rows:
            row.use_count += 1
            row.last_used_at = now
        await db.flush()

    async def prompt_block(
        self,
        db: AsyncSession,
        user: User,
        *,
        query: str | None = None,
        limit: int = 5,
    ) -> str:
        rows = await self.search(db, user, query, limit=limit)
        # 偏好 / 关注点是长期约束，不依赖关键词命中，始终带上（最多 2 条）
        prefs = list(
            (
                await db.scalars(
                    select(UserMemory)
                    .where(
                        UserMemory.user_id == user.id,
                        UserMemory.kind.in_(("preference", "concern")),
                    )
                    .order_by(UserMemory.importance.desc(), UserMemory.updated_at.desc())
                    .limit(2)
                )
            ).all()
        )
        merged: list[UserMemory] = []
        seen: set[int] = set()
        for row in [*prefs, *rows]:
            if row.id in seen:
                continue
            seen.add(row.id)
            merged.append(row)
        rows = merged[:limit]

        if not rows:
            return ""
        await self.touch(db, rows)
        lines = [f"- [{KIND_LABELS.get(row.kind, row.kind)}] {row.content}" for row in rows]
        return (
            "## 关于这位家长的长期记忆（之前对话里记下的，回答时请优先结合）\n"
            + "\n".join(lines)
        )


memory_service = MemoryService()
