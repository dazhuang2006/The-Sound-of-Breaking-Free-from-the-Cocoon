"""会话记忆：异步 checkpointer（SQLite）。

对齐 CodePilot AI 的 `agent/store/persistence.py`：
- 一个进程只开一个 aiosqlite 连接并复用（aiosqlite 的连接跑在独立线程里，
  每次新建都会多一个线程，进程退出时也不会自己收掉）；
- 开 WAL + busy_timeout：读不阻塞写，并发写等待而不是立刻报 locked；
- 服务 shutdown 时显式关连接，否则进程退不掉。
"""

from __future__ import annotations

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from backend.app.core.settings import get_settings

_async_saver: AsyncSqliteSaver | None = None
_async_conn: aiosqlite.Connection | None = None


async def get_async_checkpointer() -> AsyncSqliteSaver:
    """返回进程内复用的 AsyncSqliteSaver，表结构自动建。"""
    global _async_saver, _async_conn
    if _async_saver is not None:
        return _async_saver

    settings = get_settings()
    path = settings.checkpoint_db_path
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = await aiosqlite.connect(str(path))
    await _apply_pragmas(conn, settings.sqlite_busy_timeout_ms)
    saver = AsyncSqliteSaver(conn)
    await saver.setup()  # 建 checkpoints / writes 表

    _async_conn = conn
    _async_saver = saver
    return saver


async def close_async_checkpointer() -> None:
    """关掉异步连接；不关的话进程会挂在 aiosqlite 的工作线程上。"""
    global _async_saver, _async_conn
    if _async_conn is not None:
        await _async_conn.close()
    _async_conn = None
    _async_saver = None


async def _apply_pragmas(conn: aiosqlite.Connection, timeout_ms: int) -> None:
    await conn.execute("PRAGMA journal_mode=WAL")
    await conn.execute("PRAGMA synchronous=NORMAL")
    await conn.execute(f"PRAGMA busy_timeout={timeout_ms}")
    await conn.commit()
