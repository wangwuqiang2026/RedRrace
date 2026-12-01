"""元问题直答：能力/用法/问候类问题不查知识库，直接返回内置文案。

这类问题问的是系统本身，不是红色文化史实。原先它们和知识类问题共用一条
「检索 → 阈值 → 拒答」链，分数低于 0.41 就被判 not_covered，出现
「当前知识库未收录这个问题」——答非所问。本文件钉死新行为：

1. 元问题：不检索、不调模型，返回非空答案；
2. 知识类问题（含带能力措辞的长问句）仍走原检索链，不被误伤；
3. 直答照常写 qa_logs，refused=0 且 gate_note 留痕。
"""

from __future__ import annotations

import sqlite3
import time
from itertools import pairwise

import pytest

from app.db.migrate import migrate
from app.qa.pipeline import answer_question
from app.qa.schemas import AskRequest


class FakeIndex:
    """计数用替身：元问题若触发检索，calls 会 > 0。"""

    def __init__(self, hits=None):
        self.hits = hits or []
        self.calls = 0

    def search(self, question, k, *, rerank=True):
        self.calls += 1
        return self.hits


class FakeModel:
    """计数用替身：元问题若调用生成模型，calls 会 > 0。"""

    def __init__(self):
        self.calls = 0

    def generate(self, question, evidence):
        self.calls += 1
        return "不应被调用"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "qa.db"
    migrate(path)
    return path, tmp_path


def ask(question, db_path, root, index, model):
    return answer_question(
        AskRequest(question=question), db_path=db_path, index=index,
        model=model, threshold=0.41, data_dir=root,
    )


def test_capability_question_answered_without_retrieval(db):
    db_path, root = db
    index, model = FakeIndex(), FakeModel()
    out = ask("你能干什么", db_path, root, index, model)
    assert out.refusal is False
    assert out.answer.strip()
    assert out.citations == []
    assert index.calls == 0, "元问题不应触发知识库检索"
    assert model.calls == 0, "元问题不应调用生成模型"


def test_greeting_question_answered_without_retrieval(db):
    db_path, root = db
    index, model = FakeIndex(), FakeModel()
    out = ask("你好", db_path, root, index, model)
    assert out.refusal is False and out.answer.strip()
    assert index.calls == 0 and model.calls == 0


def test_usage_question_answered_without_retrieval(db):
    db_path, root = db
    index, model = FakeIndex(), FakeModel()
    out = ask("怎么用", db_path, root, index, model)
    assert out.refusal is False and out.answer.strip()
    assert index.calls == 0 and model.calls == 0


def test_knowledge_question_still_uses_retrieval(db):
    db_path, root = db
    index, model = FakeIndex(), FakeModel()
    out = ask("某校何时创设？", db_path, root, index, model)
    assert out.refusal is True, "知识类问题仍应走原拒答链"
    assert index.calls == 1, "知识类问题必须真的检索"


def test_long_question_with_capability_phrase_still_retrieves(db):
    """「你能帮我查一下……吗」是知识请求，不能被能力类短语误截。"""
    db_path, root = db
    index, model = FakeIndex(), FakeModel()
    ask("你能帮我查一下某校的创设时间吗？", db_path, root, index, model)
    assert index.calls == 1, "带能力措辞的长问句仍应检索知识库"


def test_meta_answer_is_logged_as_non_refusal(db):
    db_path, root = db
    out = ask("你能干什么", db_path, root, FakeIndex(), FakeModel())
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT refused, answer, gate_note FROM qa_logs").fetchone()
    assert row is not None
    assert row[0] == 0 and row[1] == out.answer
    assert "元问题" in row[2], "审核台要能看出这条没走知识库"


def test_meta_answer_streams_chunks_matching_final_answer(db):
    """流式路径：元问题按小片段推 delta，且拼接结果与 result.answer 逐字一致。"""
    db_path, root = db
    deltas: list[str] = []
    stages: list[str] = []
    out = answer_question(
        AskRequest(question="你能干什么"), db_path=db_path, index=FakeIndex(),
        model=FakeModel(), threshold=0.41, data_dir=root,
        on_stage=stages.append, on_delta=deltas.append,
    )
    assert deltas, "流式路径没有推送 delta，界面不会出现打字机效果"
    assert len(deltas) > 10, "应按小片段推送，不是整句一坨蹦出"
    assert "".join(deltas) == out.answer, "delta 拼接必须与最终答案逐字一致"


def test_meta_answer_delta_events_are_paced(db):
    """delta 要像打字机一样平滑流出：小片段 + 短间隔，而不是整句蹦出来。"""
    db_path, root = db
    stamps: list[float] = []
    answer_question(
        AskRequest(question="你能干什么"), db_path=db_path, index=FakeIndex(),
        model=FakeModel(), threshold=0.41, data_dir=root,
        on_delta=lambda _text: stamps.append(time.monotonic()),
    )
    assert len(stamps) > 10, "应按小片段推送，不是整句蹦出"
    gaps = [b - a for a, b in pairwise(stamps)]
    assert all(0.005 <= gap < 0.1 for gap in gaps), f"节奏不流畅：{gaps}"
