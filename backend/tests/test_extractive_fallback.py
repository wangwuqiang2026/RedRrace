"""闸门放行但生成模型判【无证据】时的抽取式兜底回答（log_id=106 真正诉求）。

实测背景：问「共产党」，检索命中 8 条、top_score 0.602 > 阈值 0.41（闸门放行），
但模型输出【无证据】，流水线一句话推翻检索结果去拒答。用户要的是"根据知识库回答"：
库里有相关材料，就该用命中的证据条目逐字作答（每条带 [n]、可回链），而不是拒答。

回答用 Markdown 分层组织（标题 + 加粗字段 + 引文块），避免堆成一大段不可读。

红线：抽取内容逐字来自 evidence 字段（subject/predicate/value/quote），不编造、不推断。
闸门**未**放行（空证据/低分）时仍走原拒答，本兜底不介入。
"""

from __future__ import annotations

from app.qa.prompt import NO_EVIDENCE_MARK
from app.qa.schemas import AskRequest
from test_ask_examples import FakeIndex, FakeModel, hit, seeded_db  # noqa: F401  fixtures


class NoEvidenceStreamModel(FakeModel):
    """同步与流式都输出【无证据】的替身（走流式分支用）。"""

    def generate_stream(self, question, evidence, on_chunk):
        self.calls += 1
        on_chunk(NO_EVIDENCE_MARK)
        return NO_EVIDENCE_MARK


# ── 核心行为：闸门放行 + 模型无证据 → 抽取式回答（非拒答）────────────────────
def test_no_evidence_with_gate_pass_becomes_extractive_answer(seeded_db):
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    out = answer_question(AskRequest(question="共产党"), db_path=db,
                          index=FakeIndex([hit()]), model=FakeModel(draft=NO_EVIDENCE_MARK),
                          threshold=0.41, data_dir=root)
    assert out.refusal is False, "闸门放行时不应因模型无证据而拒答"
    assert out.answer.strip(), "应给出基于证据的回答"
    assert "[1]" in out.answer, "每条抽取内容要带引用编号"
    assert out.citations, "回答要带可回链的出处"


def test_extractive_answer_is_markdown_structured(seeded_db):
    """回答用 Markdown 分层：概述 + 证据标题(###) + 加粗字段 + 引文块(>)。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    out = answer_question(AskRequest(question="共产党"), db_path=db,
                          index=FakeIndex([hit()]), model=FakeModel(draft=NO_EVIDENCE_MARK),
                          threshold=0.41, data_dir=root)
    a = out.answer
    assert "### 1." in a, "每条证据应有 Markdown 标题"
    assert "**创设时间**" in a, "字段应用 Markdown 加粗"
    assert "> 原文：" in a, "原文应用 Markdown 引文块分层"
    assert a.count("###") >= 1


def test_extractive_answer_is_verbatim_from_evidence(seeded_db):
    """抽取内容逐字来自证据条目——不编造、不推断。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    out = answer_question(AskRequest(question="共产党"), db_path=db,
                          index=FakeIndex([hit()]), model=FakeModel(draft=NO_EVIDENCE_MARK),
                          threshold=0.41, data_dir=root)
    assert "一九二五年" in out.answer, "取值应逐字出现在回答里"
    assert "该校于一九二五年创设" in out.answer, "原文引文应逐字出现在回答里"
    assert out.citations[0].source.title == "某校简史"
    assert "。。" not in out.answer, "reference_text 末尾句号与拼接句号不得叠成双句号"


def test_extractive_markdown_collapses_double_periods():
    """取值自带句号时不出现「。。」,且史实逐字保留。"""
    from app.qa.evidence import Evidence
    from app.qa.pipeline import _extractive_markdown
    from app.qa.schemas import Locator, SourceOut

    src = SourceOut(
        source_id="S001", title="某刊简史", publisher="出版社", publish_date="2020",
        url_or_path="x", access_date="2026-11-27", license_note="公开",
        corpus_tier="核心", media_type="文章",
    )
    e = Evidence(
        claim_id=1, card_id=1, source_id="S001", subject="某刊", predicate="主要内容",
        value="1920年创刊。", quote="该刊于1920年创刊。", score=0.6, source=src,
        locator=Locator(quote="该刊于1920年创刊。"),
    )
    md = _extractive_markdown("某刊", [e])
    assert "。。" not in md
    assert "该刊于1920年创刊" in md
    assert "[1]" in md


def test_extractive_answer_carries_audit_numbers(seeded_db):
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    out = answer_question(AskRequest(question="共产党"), db_path=db,
                          index=FakeIndex([hit()]), model=FakeModel(draft=NO_EVIDENCE_MARK),
                          threshold=0.41, data_dir=root)
    assert out.retrieved_count == 1 and out.top_score == 0.8 and out.threshold == 0.41
    assert "抽取" in out.gate_note, "审核台要能区分抽取式回答与生成式回答"


# ── 边界：闸门未放行仍拒答（兜底不越界）────────────────────────────────────
def test_empty_evidence_still_refuses(seeded_db):
    """检索空：闸门在调模型前就拒答，抽取兜底不介入。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    model = FakeModel()
    out = answer_question(AskRequest(question="库外问题"), db_path=db,
                          index=FakeIndex([]), model=model, threshold=0.41, data_dir=root)
    assert out.refusal is True and out.refusal_reason == "no_evidence"
    assert model.calls == 0


# ── 流式路径同样生效 ────────────────────────────────────────────────────────
def test_stream_no_evidence_with_gate_pass_becomes_extractive(seeded_db):
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    deltas: list[str] = []
    out = answer_question(AskRequest(question="共产党"), db_path=db,
                          index=FakeIndex([hit()]), model=NoEvidenceStreamModel(),
                          threshold=0.41, data_dir=root,
                          on_delta=lambda s: deltas.append(s))
    assert out.refusal is False
    assert "抽取" in out.gate_note or deltas


def test_normal_generated_answer_unchanged(seeded_db):
    """模型正常作答时行为零改动——抽取兜底只在【无证据】时介入。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    out = answer_question(AskRequest(question="某校何时创设？"), db_path=db,
                          index=FakeIndex([hit()]), model=FakeModel(),
                          threshold=0.41, data_dir=root)
    assert out.refusal is False
    assert out.answer == "某校于一九二五年创设[1]。"
