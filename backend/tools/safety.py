"""医疗安全工具。

安全边界始终由规则引擎（`services/safety.py`）确定，模型只负责把结论说人话：
- `check_safety`：用户这句话踩没踩红线（急症 / 求诊断 / 用药 / 未证实疗法）；
- `review_reply`：模型自己写的草稿有没有越界，越界时给出可直接替换的版本。
"""

from __future__ import annotations

from langchain_core.tools import tool

from backend.app.services.safety import assess_input, ensure_disclaimer, review_output


@tool(parse_docstring=True)
def check_safety(text: str) -> str:
    """检查家长这句话是否涉及急症、求诊断、具体用药或未证实疗法。

    什么时候用：任何看起来像医疗判断、危险行为、用药剂量的问题，先查一遍再回答；
    返回 level 为 redirect / emergency 时，必须原样使用返回的建议话术，不要自己改写。

    Args:
        text: 家长的原话（或摘要）。
    """
    verdict = assess_input(text)
    lines = [f"level={verdict.level}"]
    if verdict.categories:
        lines.append("categories=" + ",".join(verdict.categories))
    if verdict.matched:
        lines.append("matched=" + "、".join(verdict.matched))
    if verdict.message:
        lines.append("必须使用的建议话术：")
        lines.append(verdict.message)
    if verdict.level == "normal":
        lines.append("未命中红线，可以正常回答；仍然不能做诊断、不能给用药剂量。")
    return "\n".join(lines)


@tool(parse_docstring=True)
def review_reply(text: str) -> str:
    """审一遍准备发给家长的回复，返回违规点与补了免责声明的版本。

    什么时候用：回复里出现诊断、用药、疗效承诺等表述时自查。

    Args:
        text: 待发布的回复全文。
    """
    review = review_output(text)
    lines = [f"passed={'true' if review.passed else 'false'}"]
    if review.violations:
        lines.append("violations=" + "、".join(review.violations))
    lines.append("建议版本：")
    lines.append(ensure_disclaimer(review.text))
    return "\n".join(lines)
