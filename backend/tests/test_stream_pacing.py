"""答案流式打字机节奏（与 meta 问题同口径）：校验通过后按小片段推 delta，拼回与 result 逐字一致。

实测用户反馈「流式输出一段一段出来」：旧实现把整句（Markdown 化后常是一个列表项 50–100 字）
校验通过后一次性 on_delta，界面一次蹦一大块。元问题路径早已有打字机标准（见 test_meta_answer.py
的 _STREAM_CHUNK=3 / 间隔 0.025s），本文件把同一标准套到答案生成路径。

红线不变：只推已通过三层校验的内容；delta 拼接必须与 result.answer 逐字一致。
"""

from __future__ import annotations

from itertools import pairwise
import time

from app.qa.prompt import NO_EVIDENCE_MARK
from app.qa.schemas import AskRequest
from test_ask_examples import FakeIndex, FakeModel, hit, seeded_db  # noqa: F401  fixtures


class DraftModel(FakeModel):
    """返回一段多句 Markdown 草稿，模拟真实模型输出。"""

    def __init__(self, draft: str):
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


def test_answer_delta_streams_in_small_chunks(seeded_db):
    """校验通过后按小片段推 delta，不是整句一坨蹦出。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    deltas: list[str] = []
    out = answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(DRAFT),
        threshold=0.41, data_dir=root, on_delta=deltas.append,
    )
    assert out.refusal is False
    assert len(deltas) > 10, f"应按小片段推送，实际只有 {len(deltas)} 段：{deltas}"


def test_answer_delta_concatenates_to_result_verbatim(seeded_db):
    """delta 拼接必须与最终答案逐字一致（打字机内容不跳动）。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    deltas: list[str] = []
    out = answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(DRAFT),
        threshold=0.41, data_dir=root, on_delta=deltas.append,
    )
    assert "".join(deltas) == out.answer, "delta 拼接与 result 不一致，界面会跳"


def test_answer_delta_events_are_paced(seeded_db):
    """delta 像打字机一样平滑流出：小片段 + 短间隔（5ms–100ms），不是整句蹦。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    stamps: list[float] = []
    answer_question(
        AskRequest(question="某校何时创设？"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(DRAFT),
        threshold=0.41, data_dir=root,
        on_delta=lambda _text: stamps.append(time.monotonic()),
    )
    assert len(stamps) > 10, "应按小片段推送，不是整句蹦出"
    gaps = [b - a for a, b in pairwise(stamps)]
    assert all(0.005 <= gap < 0.1 for gap in gaps), f"节奏不流畅：{gaps[:10]}"


def test_extractive_fallback_also_streams_in_small_chunks(seeded_db):
    """抽取式兜底回答同样按小片段推（模型判无证据路径）。"""
    from app.qa.pipeline import answer_question

    db, root = seeded_db
    deltas: list[str] = []
    out = answer_question(
        AskRequest(question="共产党"), db_path=db,
        index=FakeIndex([hit()]), model=DraftModel(NO_EVIDENCE_MARK),
        threshold=0.41, data_dir=root, on_delta=deltas.append,
    )
    assert out.refusal is False
    assert len(deltas) > 6, f"抽取式回答也应按小片段推送：{deltas}"
    assert "".join(deltas) == out.answer
