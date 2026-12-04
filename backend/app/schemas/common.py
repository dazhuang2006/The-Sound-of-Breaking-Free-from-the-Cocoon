"""通用响应模型。"""

from __future__ import annotations

from pydantic import BaseModel


class MessageResponse(BaseModel):
    message: str
