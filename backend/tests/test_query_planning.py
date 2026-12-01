"""检索前的查询规划：模型决定要不要查库，要查就把口语问句收敛成检索词。

实测痛点（qa_logs log_id=146）：前端原句「介绍一下五四运动」直接检索，top_k=8 把
周恩来、方志敏纪念馆等无关条目塞进证据集，模型只敢写两句，其中一句又被校验剔除，
用户只看到一句话。规划层负责两件事：判断是否需要检索；把口语问题收敛成核心检索词。
模型没有 `plan` 接口（老实现/测试替身）时静默回退原句检索，不改既有契约。
"""

from __future__ import annotations

import sqlite3

import pytest
from helpers import VALID_ROW

from app.db.migrate import migrate
from app.qa.planning import (
    QueryPlan,
    build_free_prompt,
    build_plan_prompt,
    parse_plan_response,
)
from app.qa.pipeline import answer_question
from app.qa.schemas import AskRequest
from app.retrieval.backend import Hit


class PlanModel:
    def __init__(self, plan=None, free="你好，这是模型自己的回答", boom=False):
        self.plan_result = plan
        self.free = free
        self.boom = boom
        self.plan_calls = 0
        self.free_calls = 0

    def plan(self, question):
        self.plan_calls += 1
        if self.boom:
            raise RuntimeError("model service unavailable")
        return self.plan_result

    def generate_free(self, question):
        self.free_calls += 1
        return self.free

    def generate(self, question, evidence):
        return "某校于一九二五年创设[1]。"


class RecordingIndex:
    def __init__(self, hits):
        self.hits = hits
        self.queries: list[str] = []

    def search(self, question, k, *, rerank=True):
        self.queries.append(question)
        return self.hits[:k]


@pytest.fixture
def seeded_db(tmp_path):
    db = tmp_path / "qa.db"
    migrate(db)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO sources (source_id,title,publisher,publish_date,url_or_path,access_date,"
            "license_note,corpus_tier,media_type,verified) VALUES (?,?,?,?,?,?,?,?,?,1)",
            ("S001", "某校简史", "人民出版社", "1985", "data/raw/articles/S001.html",
             "2026-11-28", "公开", "核心", "文章"),
        )
        conn.execute("INSERT INTO cards (card_id,source_id,type,name,summary) VALUES (1,'S001','event','某校','1925年创设')")
        conn.execute(
            "INSERT INTO claims (claim_id,card_id,source_id,subject,predicate,value,quote,locator,confidence) "
            "VALUES (1,1,'S001','某校','创设时间','一九二五年','该校于一九二五年创设',?,0.95)",
            ('{"heading_path":["沿革"]}',),
        )
    return db, tmp_path


def hit(claim_id=1, score=0.8):
    return Hit(claim_id=claim_id, card_id=1, score=score, dense_score=score,
               sparse_score=None, rerank_score=None)


def run(model, index, seeded, question="介绍一下五四运动", top_k=8):
    db, root = seeded
    return answer_question(AskRequest(question=question, top_k=top_k), db_path=db,
                           index=index, model=model, threshold=0.41, data_dir=root)


# ── 规划结果的解析 ────────────────────────────────────────────────────────────
def test_plan_prompt_asks_for_retrieval_decision_and_rewritten_queries():
    prompt = build_plan_prompt("介绍一下五四运动")
    assert "need_retrieval" in prompt and "search_queries" in prompt
    assert "介绍一下五四运动" in prompt


def test_free_prompt_forbids_fabricated_sources():
    prompt = build_free_prompt("1+1等于几")
    assert "不需要查询" in prompt
    assert "不要编造引用编号" in prompt
    assert "1+1等于几" in prompt


def test_parse_plan_response_accepts_json_code_fence():
    raw = '```json\n{"need_retrieval": true, "search_queries": ["五四运动"], "reason": "史实问题"}\n```'
    plan = parse_plan_response(raw)
    assert plan is not None
    assert plan.need_retrieval is True
    assert plan.search_queries == ["五四运动"]


def test_parse_plan_response_rejects_garbage():
    assert parse_plan_response("抱歉，我无法完成这个请求。") is None


# ── pipeline 接入 ─────────────────────────────────────────────────────────────
def test_pipeline_retrieves_with_rewritten_query(seeded_db):
    model = PlanModel(plan=QueryPlan(True, ["五四运动"], "口语问句收敛"))
    index = RecordingIndex([hit()])
    run(model, index, seeded_db)
    assert index.queries == ["五四运动"], f"检索仍用原句：{index.queries}"


def test_pipeline_answers_directly_when_model_decides_no_retrieval(seeded_db):
    model = PlanModel(plan=QueryPlan(False, [], "通用问题"), free="1 + 1 = 2")
    index = RecordingIndex([hit()])
    out = run(model, index, seeded_db, question="1+1等于几")
    assert index.queries == [], "不需要查库时不应检索"
    assert model.free_calls == 1
    assert out.refusal is False and out.citations == []
    assert "未经知识库校验" in out.answer


def test_pipeline_falls_back_to_original_query_without_plan_interface(seeded_db):
    class LegacyModel:
        def generate(self, question, evidence):
            return "某校于一九二五年创设[1]。"

    index = RecordingIndex([hit()])
    out = run(LegacyModel(), index, seeded_db, question="介绍一下某校")
    assert index.queries == ["介绍一下某校"]
    assert out.refusal is False


def test_pipeline_falls_back_to_original_query_when_plan_call_fails(seeded_db):
    model = PlanModel(boom=True)
    index = RecordingIndex([hit()])
    out = run(model, index, seeded_db, question="介绍一下某校")
    assert index.queries == ["介绍一下某校"]
    assert out.refusal is False


def test_pipeline_caps_candidates_before_generation(seeded_db):
    """多召回的无关条目不进提示词：8 条候选收敛到 6 条。"""
    model = PlanModel(plan=QueryPlan(True, ["某校"], "史实问题"))
    index = RecordingIndex([hit(i, 0.8 - i * 0.01) for i in range(1, 9)])
    out = run(model, index, seeded_db, top_k=8)
    assert out.retrieved_count == 6, f"候选未收敛：{out.retrieved_count}"
