"""长期记忆接口模型。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=200, description="一句话事实")
    kind: str = Field(default="fact", description="preference / fact / concern / goal")
    importance: int = Field(default=3, ge=1, le=5)


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    content: str
    child_id: int | None = None
    source: str = "agent"
    importance: int = 3
    use_count: int = 0
    created_at: datetime
    updated_at: datetime
