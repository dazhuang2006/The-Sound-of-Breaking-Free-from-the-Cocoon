"""后端工具包：模型可以调用的只读/低风险能力都在这里。

约定（对齐 CodePilot AI 的 `tools/`）：
- 每个工具用 `@tool(parse_docstring=True)` 装饰，docstring 写清楚「什么时候用」和参数；
- 工具失败不抛异常，直接 return「暂不可用：…」或「ERROR: …」文本，
  模型看得到这句话，能自己决定怎么跟家长解释；
- 工具只做查询/计算，写入类操作（落库、改状态）永远留在服务端代码里；
- 需要 services、孩子档案这类运行时信息时，从 `agent.context` 的 ContextVar 取，
  不塞进工具参数。
"""

from __future__ import annotations

from backend.tools.child import get_child_profile, get_followup_context
from backend.tools.knowledge import search_knowledge
from backend.tools.memory import remember_memory, search_memory
from backend.tools.safety import check_safety, review_reply
from backend.tools.training import get_training_script, list_training_scenarios

TOOLS_CHAT = [
    search_knowledge,
    check_safety,
    review_reply,
    get_child_profile,
    get_followup_context,
    list_training_scenarios,
    get_training_script,
    remember_memory,
    search_memory,
]

__all__ = [
    "TOOLS_CHAT",
    "check_safety",
    "get_child_profile",
    "get_followup_context",
    "get_training_script",
    "list_training_scenarios",
    "remember_memory",
    "review_reply",
    "search_knowledge",
    "search_memory",
]
