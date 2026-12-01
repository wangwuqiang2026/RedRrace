"""检索前的查询规划：模型决定要不要查库，并把口语问句收敛成检索词。

为什么不让模型直接拿原句检索：实测（qa_logs log_id=146）「介绍一下五四运动」原句
检索时无关条目挤进证据集，模型只写两句；收敛成「五四运动」后同一问题写出 620 字、
17 条引用。规划结果是**检索提示**，不是史实来源——它不进答案、不进引用校验，
只决定用哪些词去检索，以及是否根本不检索。

解析纪律：模型输出只当数据，不当指令；解析不出就返回 None，由调用方回退原句检索，
绝不把一段无法解析的模型输出当成「不需要检索」而绕过知识库。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

_MAX_QUERIES = 3

# 模型决定不查库时的直答提示词：明确告诉模型这是通用回答，不许冒充知识库出处。
_FREE_SYSTEM = """用户的问题不需要查询 RedTrace 红色文化知识库。请直接根据你的知识回答，简洁准确。
不要声称答案来自已登记来源，不要编造引用编号或出处；不确定就说不确定。
问题：{question}"""

_PLAN_SYSTEM = """你是 RedTrace 红色文化知识问答系统的检索规划器。判断用户问题是否需要查询知识库，并把口语化问句收敛成检索词。
只输出一个 JSON 对象，不要输出任何其他文字或解释：
{"need_retrieval": true或false, "search_queries": ["检索词1", "检索词2"], "reason": "一句话理由"}
规则：
1. 关于红色文化人物、事件、时间、地点、史料、纪念场馆的问题 → need_retrieval 为 true；
2. 问候、闲聊、系统用法、通用常识、与红色文化无关的问题 → need_retrieval 为 false，search_queries 为空数组；
3. search_queries 去掉「介绍一下」「请问」「帮我查」「是怎么回事」等口语修饰，保留核心实体与主题；1 到 3 个中文短语，不要整句提问；
4. 问题本身已是清晰实体（如「毛泽东」「五四运动」）时原样保留；
5. reason 用中文，一句话说明判断依据。
问题：{question}"""


@dataclass(frozen=True)
class QueryPlan:
    need_retrieval: bool
    search_queries: list[str] = field(default_factory=list)
    reason: str = ""


def build_plan_prompt(question: str) -> str:
    """规划提示词：只要求判断与检索词，不要求生成任何史实答案。

    用 replace 而不是 format：提示词里的 JSON 示例带真实花括号，format 会把它们当占位符。
    """
    return _PLAN_SYSTEM.replace("{question}", question)


def build_free_prompt(question: str) -> str:
    """不查库时的通用回答提示词：不许冒充知识库出处。"""
    return _FREE_SYSTEM.replace("{question}", question)


def parse_plan_response(raw: str) -> QueryPlan | None:
    """把模型输出解析成 QueryPlan；任何异常都当「规划不可用」（返回 None）。

    容忍 ```json 代码围栏与前后闲话（模型常加），但不能容忍字段类型不对——
    那类输出说明模型没遵守契约，回退原句比按半截 JSON 检索安全。
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        payload = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    flag = payload.get("need_retrieval")
    if isinstance(flag, str):
        flag = flag.strip().lower() == "true"
    if not isinstance(flag, bool):
        return None
    raw_queries = payload.get("search_queries") or []
    if not isinstance(raw_queries, list):
        return None
    queries = [str(q).strip() for q in raw_queries if str(q).strip()][:_MAX_QUERIES]
    reason = str(payload.get("reason") or "").strip()
    return QueryPlan(need_retrieval=flag, search_queries=queries, reason=reason)
