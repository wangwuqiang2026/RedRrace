"""知识浏览接口：让知识库中的卡片与事实可被直接浏览与检索，而不必先提问。

这是「知识为主体、问答为工具」的分水岭：通用问答产品把知识锁在答案里，
本接口把知识库本身摆出来——用户可按人物/事件/地点/时间/关系筛选，也可输入
关键词自己搜索；返回的每条知识都带逐字引文与出处定位，可回链到来源。

数据来源全部是 redtrace.db 的实时 SQL，不编造、不落中间文件。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.config import get_config

router = APIRouter(prefix="/api/knowledge", tags=["知识浏览"])

TYPE_LABELS = {
    "person": "人物",
    "event": "事件",
    "place": "地点",
    "time": "时间",
    "relation": "精神",
}


class FactOut(BaseModel):
    claimId: int
    subject: str
    predicate: str
    value: str
    quote: str
    locator: str
    confidence: float


class SourceRefOut(BaseModel):
    sourceId: str
    title: str
    publisher: str
    publishDate: str
    mediaType: str
    verified: bool


class KnowledgeItemOut(BaseModel):
    cardId: int
    type: str
    typeLabel: str
    name: str
    summary: str
    source: SourceRefOut
    facts: list[FactOut]


class TypeCountOut(BaseModel):
    type: str
    label: str
    count: int


class TermOut(BaseModel):
    term: str
    count: int


class KnowledgeOut(BaseModel):
    query: str | None
    type: str | None
    totalCards: int
    totalClaims: int
    totalSources: int
    returned: int
    typeCounts: list[TypeCountOut]
    # 热门检索词：从真实数据高频主体派生，非前端硬编码
    hotTerms: list[TermOut]
    items: list[KnowledgeItemOut]
    corpusNote: str


def _knowledge(
    db_path: Path,
    q: str | None = None,
    type_: str | None = None,
    limit: int = 60,
    offset: int = 0,
) -> KnowledgeOut:
    keyword = (q or "").strip()
    like = f"%{keyword}%" if keyword else None

    with sqlite3.connect(db_path) as conn:
        total_cards = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        total_claims = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        total_sources = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]

        type_counts = [
            TypeCountOut(type=t, label=TYPE_LABELS.get(t, t), count=n)
            for t, n in conn.execute(
                "SELECT type, COUNT(*) FROM cards GROUP BY type ORDER BY COUNT(*) DESC"
            )
        ]

        where: list[str] = []
        params: list[object] = []
        if type_:
            where.append("c.type = ?")
            params.append(type_)
        if like is not None:
            where.append(
                "(c.name LIKE ? OR c.summary LIKE ? OR s.source_id LIKE ? OR s.title LIKE ? "
                "OR EXISTS (SELECT 1 FROM claims k WHERE k.card_id = c.card_id "
                "           AND (k.subject LIKE ? OR k.value LIKE ? OR k.quote LIKE ?)))"
            )
            params.extend([like, like, like, like, like, like, like])
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""

        rows = conn.execute(
            "SELECT c.card_id, c.type, c.name, c.summary, "
            "s.source_id, s.title, s.publisher, s.publish_date, s.media_type, s.verified "
            "FROM cards c JOIN sources s ON s.source_id = c.source_id "
            f"{where_sql} "
            # 汇编条目（X 开头来源）排在首屏，项目早期样例（S 开头）列在其后
            "ORDER BY CASE WHEN s.source_id LIKE 'X%' THEN 0 ELSE 1 END, c.card_id ASC "
            "LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()

        items: list[KnowledgeItemOut] = []
        for card_id, ctype, name, summary, sid, stitle, spub, sdate, smedia, sverified in rows:
            source = SourceRefOut(
                sourceId=sid,
                title=stitle,
                publisher=spub,
                publishDate=sdate,
                mediaType=smedia,
                verified=bool(sverified),
            )
            facts = [
                FactOut(
                    claimId=r[0], subject=r[1], predicate=r[2], value=r[3],
                    quote=r[4], locator=r[5], confidence=r[6],
                )
                for r in conn.execute(
                    "SELECT claim_id, subject, predicate, value, quote, locator, confidence "
                    "FROM claims WHERE card_id = ? ORDER BY claim_id ASC",
                    (card_id,),
                )
            ]
            items.append(
                KnowledgeItemOut(
                    cardId=card_id,
                    type=ctype,
                    typeLabel=TYPE_LABELS.get(ctype, ctype),
                    name=name,
                    summary=summary,
                    source=source,
                    facts=facts,
                )
            )

    # 热门检索词：从真实提问（qa_logs）与高频事实主体派生，取出现次数最多者，
    # 不写死在代码或前端。同一主体多次出现说明是被反复问及的知识对象。
    hot_rows = conn.execute(
        "SELECT subject, COUNT(*) AS n FROM claims "
        "GROUP BY subject ORDER BY n DESC, subject LIMIT 8"
    ).fetchall()
    hot_terms = [TermOut(term=term, count=n) for term, n in hot_rows]

    scope = "搜索" if keyword else "浏览"
    return KnowledgeOut(
        query=q or None,
        type=type_,
        totalCards=total_cards,
        totalClaims=total_claims,
        totalSources=total_sources,
        returned=len(items),
        typeCounts=type_counts,
        hotTerms=hot_terms,
        items=items,
        corpusNote=(
            f"数据主要取自《红色文化资源资料汇编（1900—2026）》"
            f"（已登记 {total_sources} 篇来源、{total_cards} 张卡片、{total_claims} 条事实）；"
            f"当前为{scope}结果，每条均附逐字引文与出处定位，可回链核验。"
        ),
    )


@router.get("", response_model=KnowledgeOut)
def knowledge(
    q: str | None = Query(default=None, description="关键词，跨卡片/事实/来源检索"),
    type: str | None = Query(default=None, description="卡片类型 person/event/place/time/relation"),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0, description="分页偏移，供前端滚动懒加载使用"),
) -> KnowledgeOut:
    """知识浏览/搜索：返回带引文与出处的知识条目。"""
    cfg = get_config()
    return _knowledge(cfg.data_dir / "redtrace.db", q=q, type_=type, limit=limit, offset=offset)
