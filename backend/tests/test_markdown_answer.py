"""生成式回答也用 Markdown 分层：提示词要求格式 + 校验层容忍标记（md 标记不污染史实校验）。

实测版「毛泽东」回答是一大段纯文本——Markdown 分层此前只做了抽取式兜底，正常生成回答漏了。
本文件钉死两件事：
1. 提示词明确要求 Markdown 格式（标题/加粗/引文/列表），且递增版本号；
2. verify_answer 校验带 Markdown 标记的句子时，先剥离标记再做引文定位与语义校验，
   但保留原句（含标记）输出，前端 MarkdownAnswer 才能渲染成分层结构。
"""

from __future__ import annotations

from app.qa.prompt import build_prompt
from app.qa.schemas import Locator, SourceOut
from app.qa.evidence import Evidence
from app.qa.citation import verify_answer


def sample_evidence():
    source = SourceOut(
        source_id="S001", title="校史", publisher="人民出版社", publish_date="1985",
        url_or_path="data/raw/articles/S001.html", access_date="2026-11-13",
        license_note="公开", corpus_tier="核心", media_type="文章",
    )
    return [
        Evidence(
            claim_id=1, card_id=1, source_id="S001", subject="某校", predicate="创设时间",
            value="一九二五年", quote="该校于一九二五年创设", score=0.8, source=source,
            locator=Locator(quote="该校于一九二五年创设", heading_path=["沿革"]),
        )
    ]


# ── 提示词要求 Markdown 格式 ──────────────────────────────────────────────────
def test_prompt_requires_markdown_format():
    prompt = build_prompt("某校何时创设？", sample_evidence())
    assert "Markdown" in prompt
    assert "###" in prompt and "**" in prompt and ">" in prompt and "- " in prompt
    assert "[n]" in prompt or "[1]" in prompt, "格式要求不得与 [n] 引用标注规则冲突"


# ── 校验层：Markdown 标记不能污染史实校验，但保留在输出里 ─────────────────────
def test_markdown_heading_and_bold_survive_verification():
    """带 ### 标题和 **加粗** 的结论句应通过校验，且原样保留标记供前端渲染。"""
    draft = "### 某校沿革\n**创设时间**：该校于一九二五年创设[1]。"
    result = verify_answer(draft, sample_evidence())
    assert len(result.kept) == 1, [(v.verdict.value, v.reason) for v in result.dropped]
    assert "### 某校沿革" in result.answer_text
    assert "**创设时间**" in result.answer_text


def test_markdown_quote_block_does_not_break_quote_locator():
    """> 引文块标记不得进入引文逐字定位，否则第二层校验误杀。"""
    source_texts = {1: "校史记载：该校于一九二五年创设，沿用至今。"}
    draft = "> 原文：该校于一九二五年创设[1]。"
    result = verify_answer(draft, sample_evidence(), source_texts=source_texts)
    assert len(result.kept) == 1, [(v.verdict.value, v.reason) for v in result.dropped]
    assert "> 原文：" in result.answer_text


def test_markdown_list_item_does_not_pollute_coverage():
    """- 列表标记不得拉低事实词覆盖率导致第三层误杀。"""
    draft = "- 该校于一九二五年创设[1]。"
    result = verify_answer(draft, sample_evidence())
    assert len(result.kept) == 1, [(v.verdict.value, v.reason) for v in result.dropped]


def test_markdown_block_newlines_survive_sentence_split():
    """校验按句号切句不能把 Markdown 的块换行吞掉——否则前端解析成分层失败。

    实测：模型 draft 是「...创设[1]。\\n\\n### 沿革\\n- 某事[1]。」，
    旧实现 raw.strip() 把换行全丢了，answer 挤成一整段，MarkdownAnswer 解析不出标题/列表。
    """
    draft = "### 沿革\n- 该校于一九二五年创设[1]。\n\n### 近况\n- 该校于一九二五年创设[1]。"
    result = verify_answer(draft, sample_evidence())
    answer = result.answer_text
    assert "\n### 沿革" in answer or answer.startswith("### 沿革"), repr(answer)
    assert "\n### 近况" in answer, repr(answer)
    assert "\n- " in answer, repr(answer)
