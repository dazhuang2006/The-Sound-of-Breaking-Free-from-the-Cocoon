"""情景训练工具。

训练推进本身是状态机（`services/training.py`），必须由服务端驱动；
这里只暴露"有哪些场景、每个场景怎么练"这类只读信息，供模型向家长解释。
"""

from __future__ import annotations

from langchain_core.tools import tool

from backend.app.services.training.scripts import SCENARIOS


@tool(parse_docstring=True)
def list_training_scenarios() -> str:
    """列出内置的情景训练场景：场景 key、名称、目标、回合数。

    什么时候用：家长问"能练什么""怎么开始训练"时，先列清单再引导，
    不要让家长猜场景名；开始训练时用返回的 key。
    """
    lines = [f"共 {len(SCENARIOS)} 个场景："]
    for scenario in SCENARIOS.values():
        lines.append(
            f"- {scenario.key}：{scenario.name}｜目标：{scenario.goal}｜{len(scenario.steps)} 个回合"
        )
    lines.append("关键词示例：说「开始训练：道谢」即可进入对应场景。")
    return "\n".join(lines)


@tool(parse_docstring=True)
def get_training_script(scenario: str) -> str:
    """查看某个情景训练场景的完整脚本（每回合的问题、期望回应、提示语）。

    什么时候用：家长想知道某一步该怎么练、或孩子卡住时需要给提示。

    Args:
        scenario: 场景 key，例如 "thanks"；不确定就先调 list_training_scenarios。
    """
    key = (scenario or "").strip().lower()
    item = SCENARIOS.get(key)
    if item is None:
        return f"暂不可用：没有名为 {scenario!r} 的场景，先用 list_training_scenarios 查 key。"
    lines = [f"{item.name}（{item.key}）", f"目标：{item.goal}", f"开场：{item.intro}", ""]
    for index, step in enumerate(item.steps, start=1):
        lines.append(f"第 {index} 回合：{step.goal}")
        lines.append(f"  提问：{step.prompt}")
        lines.append(f"  可以接受：{'、'.join(step.expected)}")
        lines.append(f"  第一层提示：{step.hints[0]}")
    return "\n".join(lines)
