"""孩子档案与随访上下文工具。

这两类信息是"这次对话已经查好的事实"，放进上下文中，工具只负责格式化输出，
避免模型凭记忆编孩子的年龄、病史或上周的表现。
"""

from __future__ import annotations

from langchain_core.tools import tool

from backend.app.agent.context import MissingAgentContextError, current_agent_context


@tool(parse_docstring=True)
def get_child_profile() -> str:
    """读取当前对话绑定孩子的档案（昵称、年龄、备注），用于个性化回答。

    什么时候用：回答需要结合孩子年龄、现有能力或家长备注时；没有档案就直说没有。
    """
    try:
        ctx = current_agent_context()
    except MissingAgentContextError:
        return "暂不可用：当前不在对话请求里，拿不到孩子档案。"
    profile = ctx.child_profile or {}
    if not profile:
        return "暂不可用：这次对话没有绑定孩子档案，请家长在「档案」页选择或新建。"

    lines = []
    for key, label in (
        ("nickname", "昵称"),
        ("age_desc", "年龄"),
        ("birth_date", "出生日期"),
        ("profile_note", "家长备注"),
    ):
        value = str(profile.get(key) or "").strip()
        if value:
            lines.append(f"{label}：{value}")
    return "\n".join(lines) if lines else "档案里没有可读的字段。"


@tool(parse_docstring=True)
def get_followup_context() -> str:
    """读取最近几天的家庭随访记录摘要（家长自己填的），用于回答"最近怎么样"。

    什么时候用：家长问变化、趋势、最近表现时。没有记录就说没有，不要推测。
    """
    try:
        ctx = current_agent_context()
    except MissingAgentContextError:
        return "暂不可用：当前不在对话请求里，拿不到随访记录。"
    context = (ctx.followup_context or "").strip()
    if not context:
        return "暂不可用：没有可用的随访记录（家长还没填，或本次对话没带随访上下文）。"
    return context
