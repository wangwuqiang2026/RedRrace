"""史料透视统计接口：把知识库自身的形状与问答行为做成可查看的指标。

创新点（通用 RAG 产品不做这件事）：不只回答「史实是什么」，还回答
「这批史料本身长什么样」——覆盖度、来源贡献、说法分歧、提问热点与拒答率。

数据来源全部是 `redtrace.db` 的实时 SQL 聚合，不编造、不落中间文件。
所有结论均基于 redtrace.db 当前已登记语料，口径在响应里显式标注。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.config import get_config

router = APIRouter(prefix="/api/stats", tags=["史料透视"])


class OverviewOut(BaseModel):
    sources: int
    cards: int
    claims: int
    qa_logs: int
    refused: int
    refusal_rate: float
    corpus_note: str


class PredicateOut(BaseModel):
    predicate: str
    count: int
    subjects: int


class SourceContributionOut(BaseModel):
    source_id: str
    # 来源标题供界面展示：编号（X0001/S001）是内部标识，用户看不懂，界面改用可读标题。
    title: str
    claims: int
    cards: int


class DivergenceOut(BaseModel):
    subject: str
    predicate: str
    values: list[str] = Field(max_length=6)


class QuestionOut(BaseModel):
    question: str
    count: int
    refused: int


class StatsOut(BaseModel):
    overview: OverviewOut
    predicates: list[PredicateOut]
    sources: list[SourceContributionOut]
    divergences: list[DivergenceOut]
    hot_questions: list[QuestionOut]


def _stats(db_path: Path) -> StatsOut:
    with sqlite3.connect(db_path) as conn:
        sources, cards, claims = (
            conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("sources", "cards", "claims")
        )
        total, refused = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(refused),0) FROM qa_logs"
        ).fetchone()
        overview = OverviewOut(
            sources=sources,
            cards=cards,
            claims=claims,
            qa_logs=total,
            refused=refused,
            refusal_rate=round(refused / total, 3) if total else 0.0,
            corpus_note=(
                f"基于已登记来源（{sources} 篇、{claims} 条事实）的实时统计；"
                "数据主要取自《红色文化资源资料汇编（1900—2026）》，每条事实均可回链出处。"
            ),
        )
        predicates = [
            PredicateOut(predicate=p, count=n, subjects=s)
            for p, n, s in conn.execute(
                "SELECT predicate, COUNT(*), COUNT(DISTINCT subject) "
                "FROM claims GROUP BY predicate ORDER BY COUNT(*) DESC"
            )
        ]
        source_rows = conn.execute(
            "SELECT c.source_id, COALESCE(s.title, c.source_id) AS title, COUNT(*) AS claims, "
            "(SELECT COUNT(*) FROM cards k WHERE k.source_id = c.source_id) AS cards "
            "FROM claims c LEFT JOIN sources s ON s.source_id = c.source_id "
            "GROUP BY c.source_id ORDER BY claims DESC LIMIT 8"
        ).fetchall()
        sources_out = [
            SourceContributionOut(source_id=s, title=t, claims=n, cards=k)
            for s, t, n, k in source_rows
        ]
        divergence_rows = conn.execute(
            "SELECT subject, predicate, COUNT(*) AS n FROM claims "
            "GROUP BY subject, predicate HAVING COUNT(DISTINCT value) > 1 "
            "ORDER BY n DESC LIMIT 8"
        ).fetchall()
        divergences: list[DivergenceOut] = []
        for subject, predicate, _ in divergence_rows:
            values = [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT value FROM claims WHERE subject=? AND predicate=? "
                    "ORDER BY value LIMIT 6",
                    (subject, predicate),
                )
            ]
            divergences.append(DivergenceOut(subject=subject, predicate=predicate, values=values))
        hot_rows = conn.execute(
            "SELECT question, COUNT(*) AS n, COALESCE(SUM(refused),0) AS r "
            "FROM qa_logs GROUP BY question ORDER BY n DESC, question LIMIT 8"
        ).fetchall()
        hot_questions = [QuestionOut(question=q, count=n, refused=r) for q, n, r in hot_rows]
    return StatsOut(
        overview=overview,
        predicates=predicates,
        sources=sources_out,
        divergences=divergences,
        hot_questions=hot_questions,
    )


@router.get("/historiography", response_model=StatsOut)
def historiography() -> StatsOut:
    """史料透视：知识库覆盖度、来源贡献、说法分歧与提问热点。"""
    cfg = get_config()
    return _stats(cfg.data_dir / "redtrace.db")
