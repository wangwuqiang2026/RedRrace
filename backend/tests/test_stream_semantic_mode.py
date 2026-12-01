"""流式路径用离线语义校验，避免每句网络 embedding 造成句间停顿（用户实测反馈）。

断档实测落在句子边界、每处 ~0.9s：流式每句校验都调 _make_semantic_similarity 的
embed_query（~600ms 网络），校验完才推下一句。流式改用 verify_answer 默认离线 Dice
（决策记录 005 允许的降级口径，零网络），编号 + 引文逐字两层仍严格；同步 /api/ask
仍用向量余弦严格口径，不受影响。
"""

from __future__ import annotations

from app.qa.constants import SEMANTIC_COS_FLOOR, SEMANTIC_LEXICAL_FLOOR
from app.qa.prompt import NO_EVIDENCE_MARK
from app.qa.schemas import AskRequest
from test_ask_examples import FakeIndex, FakeModel, hit, seeded_db  # noqa: F401  fixtures


class DraftModel(FakeModel):
    def __init__(self, draft):
        super().__init__(draft=draft)
        self._draft = draft

    def generate(self, question, evidence):
        self.calls += 1
        return self._draft

    def generate_stream(self, question, evidence, on_chunk):
        self.calls += 1
        on_chunk(self._draft)
        return self._draft


DRAFT = (
    "### 沿革\n- 该校于一九二五年创设[1]。\n- 该校于一九二五年创设[1]。\n"
    "- 该校于一九二五年创设[1]。\n- 该校于一九二五年创设[1]。\n"
)


def test_stream_uses_offline_semantic_check(monkeypatch, seeded_db):
    """流式路径不注入网络 similarity_fn，用离线 Dice 默认阈值。"""
    from app.qa import pipeline as pl

    captured: list[dict] = []
    real = pl.verify_answer

    def spy(draft, evidence, **kwargs):
        captured.append(kwargs)
        return real(draft, evidence, **kwargs)

    monkeypatch.setattr(pl, "verify_answer", spy)
    db, root = seeded_db
    pl.answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(DRAFT),
        threshold=0.41, data_dir=root, on_delta=lambda _s: None,
    )
    assert captured, "流式路径应调用 verify_answer"
    for kw in captured:
        assert kw.get("similarity_fn") is None, "流式不应注入网络 embedding 校验器"
        assert kw.get("semantic_threshold", SEMANTIC_LEXICAL_FLOOR) == SEMANTIC_LEXICAL_FLOOR


def test_sync_keeps_strict_semantic_check(monkeypatch, seeded_db):
    """同步 /api/ask 仍用向量余弦严格口径，不因流式优化而降级。"""
    from app.qa import pipeline as pl

    captured: list[dict] = []
    real = pl.verify_answer

    def spy(draft, evidence, **kwargs):
        captured.append(kwargs)
        return real(draft, evidence, **kwargs)

    monkeypatch.setattr(pl, "verify_answer", spy)
    db, root = seeded_db
    pl.answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(DRAFT),
        threshold=0.41, data_dir=root,
    )
    assert captured
    for kw in captured:
        # 替身 index 无 embedder，similarity_fn 为 None 属正常；关键断言是阈值仍用严格 COS 口径
        assert kw.get("semantic_threshold") == SEMANTIC_COS_FLOOR, \
            "同步路径应保持向量余弦阈值，不因流式优化而降级"


def test_stream_no_embedding_still_enforces_citation_rules(seeded_db):
    """离线语义不是不校验：无引用编号的句子仍要被剔除。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    draft = "某校于一九二五年创设。\n- 该校于一九二五年创设[1]。"
    out = answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(draft),
        threshold=0.41, data_dir=root, on_delta=lambda _s: None,
    )
    assert out.refusal is False
    assert "[1]" in out.answer, "带引用的句子应保留"
    assert "某校于一九二五年创设。" not in out.answer.replace("该校于一九二五年创设[1]。", ""), \
        "无引用编号的句子不得进入答案"
