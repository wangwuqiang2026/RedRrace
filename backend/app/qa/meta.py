"""元问题直答：能力/用法/问候类问题不查知识库。

这些问题问的是系统本身，不是红色文化史实。原先它们和知识类问题共用一条
「检索 → 阈值 → 拒答」链，分数低于工作阈值就被判 not_covered，返回
「当前知识库未收录这个问题」——答非所问。这里在流水线检索之前把它们拦下，
返回固定文案；文案只描述本系统已具备的行为（已登记来源、逐字引文、出处回链、
冲突并列、查不到明确拒答），不引入任何知识性断言。

匹配纪律：**短句整句命中优先，长问句一律放行**。像「你能帮我查一下某校的
创设时间吗」这种带能力措辞的长问句仍是知识请求，必须继续走检索；否则就变成
用关键词巧合截走本来该查的问题（与拒绝空证据补写同一个顾虑）。
"""

from __future__ import annotations

import re

_CAPABILITY = (
    "我是 RedTrace 红色文化知识问答助手。我只依据已登记的公开出版红色文化电子书"
    "与权威官方发布文章回答，每条答案都附逐字引文与出处，引用编号可点回原文条目；"
    "不同来源记载不一致时，我会并列展示。你可以直接问我人物、事件、时间、地点等"
    "具体史实问题。知识库查不到的问题我会明确说明，不会凭空补写。"
)
_USAGE = (
    "直接在提问框输入你想了解的问题即可，例如「某次起义发生在哪一年」。回答下方的"
    "引用编号可点回知识条目查看原文与出处，也可以指定来源范围来限定检索。若问题"
    "超出已登记来源的范围，系统会明确告知，不会编造答案。"
)
_GREETING = (
    "你好，我是 RedTrace 红色文化知识问答助手。有关于红色文化史实的问题，"
    "可以直接问我。"
)

# 整句命中表：一字不差的短句，命中即返回，优先于宽松规则。
_EXACT: dict[str, str] = {
    "你好": _GREETING, "您好": _GREETING, "嗨": _GREETING, "哈喽": _GREETING,
    "hi": _GREETING, "hello": _GREETING, "在吗": _GREETING, "在么": _GREETING,
    "你是谁": _GREETING, "你叫什么": _GREETING, "你叫什么名字": _GREETING,
    "你能干什么": _CAPABILITY, "你能做什么": _CAPABILITY, "你能干嘛": _CAPABILITY,
    "你能干啥": _CAPABILITY, "你会干什么": _CAPABILITY, "你会什么": _CAPABILITY,
    "你有什么功能": _CAPABILITY, "有什么功能": _CAPABILITY,
    "介绍一下你": _CAPABILITY, "介绍一下你自己": _CAPABILITY,
    "你是做什么的": _CAPABILITY, "能做什么": _CAPABILITY,
    "怎么用": _USAGE, "怎么使用": _USAGE, "如何使用": _USAGE,
    "怎么提问": _USAGE, "使用说明": _USAGE, "帮助": _USAGE,
}

# 宽松命中用的短语：只在去掉语气词后整句仍很短时才生效。
_CAPABILITY_HINTS = (
    "你能干什么", "你能做什么", "你能干嘛", "你能干啥", "你会干什么",
    "你会什么", "你有什么功能", "有什么功能", "介绍一下你", "你是做什么的",
)
_USAGE_HINTS = ("怎么用", "怎么使用", "如何使用", "怎么提问", "使用说明")
_GREETING_HINTS = ("你好", "您好", "你是谁", "你叫什么", "在吗", "在么")

_STRIP = re.compile(r"[\s，。！？!?,.\uFF0C\u3002]+")
_FILLER = re.compile(r"(啊|呀|呢|吧|嘛|哦|哈|请问|一下)")
_MAX_BARE_LEN = 12


def _normalize(question: str) -> str:
    return _STRIP.sub("", question).lower()


def match_meta_answer(question: str) -> str | None:
    """命中元问题返回对应文案，否则返回 None（继续走知识库链）。"""
    q = _normalize(question)
    if not q:
        return None
    answer = _EXACT.get(q)
    if answer is not None:
        return answer
    bare = _FILLER.sub("", q)
    if len(bare) > _MAX_BARE_LEN:
        return None
    for hint in _CAPABILITY_HINTS:
        if hint in bare:
            return _CAPABILITY
    for hint in _USAGE_HINTS:
        if hint in bare:
            return _USAGE
    for hint in _GREETING_HINTS:
        if hint in bare:
            return _GREETING
    return None
