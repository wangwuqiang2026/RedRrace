"""引用校验按「引用对应的事实片段」比对，而不是拿整句跟每条被引证据比。

实测拒答（qa_logs log_id=143「介绍一下五四运动」）：模型按提示词输出
`- **直接原因**：中国在巴黎和会上外交失败 [2]。`，这句的事实逐字来自证据 [2]，
却被第三层以 coverage 0.667 / Dice 0.098 剔除，全部句子被剔后误报「知识库未收录」。
两个原因：
1. 模型自造的字段标签（`**直接原因**：`）不是史实，却进了 coverage 的分母；
2. 一句引多条证据时，整句里属于别条证据的事实被算进本条的 coverage 分母。

本文件钉死：剥掉结构标签 + 按引用切片段后，有据的句子放行；引用错证据仍拒答。
"""

from __future__ import annotations

from app.qa.citation import verify_answer
from app.qa.evidence import Evidence
from app.qa.schemas import Locator, SourceOut

_E2_VALUE = (
    "1919 年 5 月 4 日，因中国在巴黎和会上外交失败，北京 13 所大专学校学生 3000 余人"
    "在天安门集合示威游行，北洋军阀政府出动军警逮捕示威群众 32 人。5 月 5 日北京学生"
    "总罢课并通电全国，各地学生纷纷响应。6 月 3 日、4 日学生讲演团赴各街道演讲，政府"
    "再次派军警镇压、逮捕大批学生，激起全国各界义愤。"
)


def _source() -> SourceOut:
    return SourceOut(
        source_id="S001", title="五四运动史料", publisher="人民出版社", publish_date="1985",
        url_or_path="data/raw/articles/S001.html", access_date="2026-11-28",
        license_note="公开", corpus_tier="核心", media_type="文章",
    )


def _evidence() -> list[Evidence]:
    return [
        Evidence(
            claim_id=1, card_id=1, source_id="S001", subject="五四运动与天安门广场",
            predicate="主要内容",
            value="1919年5月4日北京大学等校学生在天安门前集会游行，标志新民主主义革命开端",
            quote="1919年5月4日北京大学等校学生在天安门前集会游行", score=0.7,
            source=_source(), locator=Locator(quote="1919年5月4日北京大学等校学生在天安门前集会游行"),
        ),
        Evidence(
            claim_id=2, card_id=2, source_id="S001", subject="五四运动",
            predicate="主要内容", value=_E2_VALUE,
            quote="因中国在巴黎和会上外交失败，北京 13 所大专学校学生 3000 余人在天安门集合示威游行",
            score=0.7, source=_source(),
            locator=Locator(quote="因中国在巴黎和会上外交失败"),
        ),
    ]


def _reason(draft: str):
    result = verify_answer(draft, _evidence())
    return [(v.verdict.value, v.reason) for v in result.dropped]


def test_field_label_does_not_dilute_fact_coverage():
    """模型自造的字段标签不是史实，不得把有据句子的覆盖率拉到门槛以下。"""
    draft = "- **直接原因**：中国在巴黎和会上外交失败 [2]。"
    result = verify_answer(draft, _evidence())
    assert len(result.kept) == 1, _reason(draft)
    assert "**直接原因**" in result.answer_text, "结构标记要留在输出里供前端渲染"


def test_multi_citation_sentence_checks_each_segment_against_own_evidence():
    """一句引两条证据时，每段只跟它自己引用的证据比，不互相稀释覆盖率。"""
    draft = (
        "\n- **地点与参与者**：北京13所大专学校学生3000余人在天安门集合示威游行 [2]；"
        "北京大学等校学生在天安门前集会游行 [1]。"
    )
    result = verify_answer(draft, _evidence())
    assert len(result.kept) == 1, _reason(draft)


def test_wrong_reference_still_rejected_after_segment_check():
    """按片段比对不是放松校验：事实不在被引证据里仍要剔除。"""
    draft = "- **直接原因**：中国在巴黎和会上外交失败 [1]。"
    result = verify_answer(draft, _evidence())
    assert result.all_rejected, [v.reason for v in result.kept]
