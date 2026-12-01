"""阶段三 T3-6：问答流水线装配（plan 步骤 1/3b/5/6）。

顺序（不可调换）：
  检索 → 证据组装 → 拒答判定（空证据/低分直接返回，**不调模型**）→ 受约束生成
  → 三层引用校验 → 全剔除转拒答 → 冲突透传 → AnswerOut + 问答日志。

依赖通过参数注入（`db_path` / `index` / `model` / `threshold` / `data_dir`），装配层
（`router.py`）从 Config 与真实 LocalBackend 构造；测试注入替身，不发真实网络请求（5.17）。
默认路径的硬不变量：`AskRequest` 的空来源范围 = 不限制（`constants.is_unrestricted`），
且 `retrieved_count > 0` 才可继续调用模型（步骤 3b）。
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import get_config
from app.qa.citation import SentenceVerdict, VerifiedAnswer, _make_citation, verify_answer
from app.qa.constants import PROMPT_VERSION, SEMANTIC_COS_FLOOR, is_unrestricted
from app.qa.evidence import Evidence, assemble
from app.qa.meta import match_meta_answer
from app.qa.prompt import NO_EVIDENCE_MARK
from app.qa.refusal import GateInput, RefusalDecision, decide_refusal, gate_explanation
from app.qa.schemas import AnswerOut, AskRequest, Citation, ConflictItem
from app.retrieval.embedding import cosine
from app.retrieval.local import LocalBackend, default_index_dir

# 句末标点：与 citation._SENTENCE_SPLIT 的后向断言同口径（标点归入前一句），
# 流式生成时据此把增量切成完整句子，切出的句子送同样的三层校验后才允许推送。
_SENTENCE_END = re.compile(r"[。！？]")

# 打字机节奏：每次推几个字符、片段间隔多少秒。整句推会「一坨一坨」蹦出来，
# 切成小片段 + 短间隔才平滑。元问题文案与答案流（含抽取式兜底）共用同一口径。
# 只在流式路径生效，同步 /api/ask 不传 on_delta，完全不受影响。
_STREAM_CHUNK = 3
_STREAM_INTERVAL = 0.025

# 送进提示词的证据上限：top_k=8 时多出的低相关条目会让模型变保守（实测 log_id=146
# 只写两句、620→91 字符）。规划层收敛检索词后，再按相似度只留前 6 条，兼顾召回与干扰。
_MAX_GENERATION_HITS = 6

# 兼容旧测试/外部引用：元问题常量别名指向同一口径。
_META_STREAM_CHUNK = _STREAM_CHUNK
_META_STREAM_INTERVAL = _STREAM_INTERVAL


def _stream_text(
    text: str,
    on_delta: Callable[[str], None] | None,
    *,
    skip_leading_wait: bool = True,
) -> None:
    """把一段已校验文本按小片段 + 短间隔推给界面，拼回去与 text 逐字一致。

    整句推（Markdown 化后一个列表项 50–100 字）会让界面「一段一段蹦」；切成 3 字片段、
    每段间隔 25ms，视觉上就是平滑打字机。内容已在调用前通过三层校验，本函数只管节奏。

    `skip_leading_wait`：本段的第一片是否免等待。单段流（元问题/抽取兜底）传 True 立即出字；
    逐句流里除第一句外传 False，让跨句边界也有 25ms 间隔，否则句与句之间会「顿一下又立刻蹦」。
    """
    if on_delta is None:
        return
    for start in range(0, len(text), _STREAM_CHUNK):
        if start or not skip_leading_wait:
            time.sleep(_STREAM_INTERVAL)
        on_delta(text[start:start + _STREAM_CHUNK])


def _is_no_evidence_mark(draft: str) -> bool:
    """生成模型按提示词输出的 `【无证据】` 是不是整段/整句的回答。

    提示词（prompt.py 第 3 条）让模型在证据不足时**只**输出这个标记、不许生成结论句。
    它是提示词与流水线之间的内部信号，不是给用户看的答案，必须在引用校验之前拦下：
    否则会被 `verify_answer` 当成没有 `[n]` 的结论句剔除，误报成 all_claims_rejected
    （实测 log_id=85）。容忍首尾空白与句末标点，但不接受「标记 + 其他正文」——那种
    仍是模型真的输出了结论，照常走校验。
    """
    return draft.strip().rstrip("。！？!?") == NO_EVIDENCE_MARK


def _extractive_markdown(question: str, evidence: list[Evidence]) -> str:
    """把命中证据组织成分层 Markdown（抽取式回答正文）。

    每条证据一个 `###` 标题（主体），字段用 `**谓词**` 加粗，原文用 `>` 引文块，
    引用编号 [n] 附在原文行末、可点回出处。内容全部逐字取自证据字段，不编造。
    """
    lines = [
        f"依据已登记来源，就「{question}」检索到 **{len(evidence)}** 条相关记载：",
        "",
    ]
    for i, e in enumerate(evidence, start=1):
        value = e.value.replace("。。", "。").rstrip("。")
        quote = e.quote.replace("。。", "。").rstrip("。")
        lines.extend([
            f"### {i}. {e.subject}",
            f"**{e.predicate}**：{value}。",
            "",
            f"> 原文：{quote}。 [{i}]",
            "",
        ])
    return "\n".join(lines).rstrip() + "\n"


def _extractive_answer(
    *,
    question: str,
    hits: list[Any],
    evidence: list[Evidence],
    decision: RefusalDecision,
    tau: float,
) -> AnswerOut:
    """闸门已放行、但生成模型判【无证据】时，改用命中证据逐字作答（抽取式回答）。

    病根（log_id=106）：闸门按 top_score 已判定证据相关（0.602 > 0.41）并放行，模型却
    输出【无证据】，流水线一句话推翻检索结果去拒答——用户看到「找不到记载」，而库里
    明明有相关材料。既然闸门已确认证据可信，这里就不再听模型的拒答，直接把命中的证据
    条目逐字组织成分层 Markdown：主体作标题、字段加粗、原文作引文块、[n] 可回链，
    内容全部来自证据字段，不编造、不推断。

    只在闸门放行后被调用（decision.refuse=False 才会走到生成阶段）；检索空/低分仍在
    `decide_refusal` 处提前拒答，本函数不介入。
    """
    citations: list[Citation] = [
        _make_citation(i, e) for i, e in enumerate(evidence, start=1)
    ]
    return AnswerOut(
        refusal=False, refusal_reason=None, answer=_extractive_markdown(question, evidence),
        citations=citations, conflicts=[], suggestions=[], elapsed_ms=0,
        retrieved_count=len(hits), top_score=decision.top_score, threshold=tau,
        gate_note=(
            f"生成模型判定证据不足（输出 {NO_EVIDENCE_MARK}），但检索命中 "
            f"{len(hits)} 条、最高匹配 {decision.top_score:.2f} 已过闸门，改用抽取式回答"
            f"（逐字取自 {len(evidence)} 条已登记证据）"
        ),
    )


def _load_source_texts(evidence: list[Evidence], data_dir: Path) -> dict[int, str] | None:
    """第二层「引文逐字定位」用的原文：从持久 parsed/<source_id>.json 读正文。

    文件不存在或没有可抽取正文时返回 None（引文来自条目表，以其自证）；显式 dict 才按查表核。
    """
    texts: dict[int, str] = {}
    for e in evidence:
        path = data_dir / "parsed" / f"{e.source_id}.json"
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        # 优先 full_text：真实 parsed 产物里它才是完整原文（smoke 实测：引文在其中命中，
        # 但 blocks[].text 按块切分会在边界切断引文，导致第二层逐字定位误判、真模型答案全被剔除）。
        full = payload.get("full_text") if isinstance(payload, dict) else None
        text = str(full).strip() if isinstance(full, str) and full.strip() else ""
        if not text:
            blocks = payload.get("blocks") if isinstance(payload, dict) else None
            if blocks:
                text = "\n".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))
        if text:
            texts[e.claim_id] = text
    return texts or None


def _write_logs(
    db_path: Path,
    request: AskRequest,
    answer: AnswerOut,
    verdicts: list[Any],
) -> None:
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO qa_logs (question, refused, refusal_reason, answer, citations, elapsed_ms, "
            "prompt_version, retrieved_count, top_score, threshold, gate_note) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                request.question, int(answer.refusal), answer.refusal_reason, answer.answer,
                json.dumps([c.model_dump(mode="json") for c in answer.citations], ensure_ascii=False),
                answer.elapsed_ms, PROMPT_VERSION, answer.retrieved_count, answer.top_score,
                answer.threshold, answer.gate_note,
            ),
        )
        log_id = cur.lastrowid
        for i, v in enumerate(verdicts, start=1):
            # audit_logs.verdict 的 CHECK 只允许 kept/dropped（阶段一 DDL）；细粒度原因码写进 reason。
            verdict_value = "kept" if v.verdict.value == "kept" else "dropped"
            conn.execute(
                "INSERT INTO audit_logs (log_id, sentence_index, sentence, citation_indexes, verdict, reason) "
                "VALUES (?,?,?,?,?,?)",
                (log_id, i, v.sentence, json.dumps(v.citation_indexes), verdict_value,
                 f"{v.verdict.value}: {v.reason}"),
            )


def _conflicts_for(db_path: Path, evidence: list[Evidence]) -> list[ConflictItem]:
    """阶段三接口占位：返回空冲突组；检测与并列装配属阶段四（预扫描 P3-6）。

    不在本阶段「看见 conflicts 表里有记录就返回一个 ConflictItem」——那会造出未经校验的
    出处并列（两条来源、引文、定位都没按契约装好），比明确留空更危险。阶段四替换本函数即可，
    流水线与 AnswerOut 契约不变。
    """
    return []


def _make_semantic_similarity(backend: Any) -> Callable[[str, Any], float | None] | None:
    """用检索阶段已缓存的证据向量 + query 侧向量算语义相似度（第三层生产口径）。

    证据向量在建索引时已落盘并由 LocalBackend 装进内存，`vector_for_claim` 直接取用；
    每句只多一次 `embed_query` 调用（query 侧 text_type，与检索同侧，不换向量空间）。
    稠密通道不可用（stub / 测试替身 / 缺向量）时返回 None，由 citation 层回退离线词级口径，
    不静默放行。
    """
    embedder = getattr(backend, "embedder", None)
    vector_for_claim = getattr(backend, "vector_for_claim", None)
    if embedder is None or vector_for_claim is None:
        return None

    # 句子向量缓存：同一句正文可能引用多条证据（verify_answer 对每条被引证据各打一次分），
    # 每打一次就 embed 一次 = 重复的网络往返（实测单次 ~600ms）。同一句只需算一次向量，
    # 与多条证据向量分别求 cos。缓存只存"句子 → 向量"，结果口径与逐次计算完全一致。
    sentence_vectors: dict[str, list[float] | None] = {}

    def score(sentence: str, evidence: Any) -> float | None:
        evidence_vector = vector_for_claim(evidence.claim_id)
        if evidence_vector is None:
            return None
        if sentence not in sentence_vectors:
            try:
                result = embedder.embed_query(sentence)
            except Exception:  # noqa: BLE001  语义打分失败一律回退离线口径，不让校验层异常打断问答
                sentence_vectors[sentence] = None
            else:
                if not getattr(result, "dense_available", False) or not result.vectors:
                    sentence_vectors[sentence] = None
                else:
                    sentence_vectors[sentence] = result.vectors[0]
        vector = sentence_vectors[sentence]
        if vector is None:
            return None
        return max(0.0, min(1.0, cosine(vector, evidence_vector)))

    return score


def answer_question(
    request: AskRequest,
    *,
    db_path: Path | None = None,
    index: Any | None = None,
    model: Any | None = None,
    threshold: float | None = None,
    data_dir: Path | None = None,
    aliases_path: Path | None = None,
    confirm: bool = False,
    on_stage: Callable[[str], None] | None = None,
    on_delta: Callable[[str], None] | None = None,
) -> AnswerOut:
    """跑一条问答，返回带出处/审计字段的 AnswerOut。

    `on_stage` 在各真实处理阶段被调用（键见 `app.qa.stages.STAGES`），供 SSE
    端点向界面播报进度；不传时流水线行为与原来完全一致。
    `on_delta` 在**每个句子通过三层校验后**被调用：按小片段（3 字 + 25ms 间隔）连续推送，
    拼回去与最终 AnswerOut.answer 逐字一致。未通过校验的句子永不推送——界面打字机显示的
    内容与最终答案同源，不会出现「先显示后被剔除」的回滚。不传时退化为整段一次性校验（原行为）。
    """
    emit = on_stage if on_stage is not None else (lambda _key: None)
    started = time.monotonic()
    cfg = get_config()
    db = Path(db_path) if db_path is not None else cfg.data_dir / "redtrace.db"
    # 真实试点库是阶段一建的 V1，没有 V2 的审计列；写日志前幂等补齐（smoke 实测暴露的部署缺口）。
    from app.db.migrate import migrate
    migrate(db)
    root = Path(data_dir) if data_dir is not None else cfg.data_dir
    tau = threshold if threshold is not None else 0.41

    # 元问题（能力/用法/问候）问的是系统本身，不是史实：在构造检索后端之前直接返回。
    # 仍照常写 qa_logs（refused=0 + gate_note 留痕），审核台能区分「直答」与「检索后回答」。
    meta_answer = match_meta_answer(request.question)
    if meta_answer is not None:
        answer = AnswerOut(
            refusal=False, refusal_reason=None, answer=meta_answer,
            citations=[], conflicts=[], suggestions=[], elapsed_ms=0,
            retrieved_count=0, top_score=None, threshold=tau,
            gate_note="元问题直答：问题关于系统自身，未检索知识库",
        )
        answer.elapsed_ms = int((time.monotonic() - started) * 1000)
        _write_logs(db, request, answer, [])
        # 按小片段推送内置文案：拼回去正好是 result.answer，前端打字机累积显示，
        # result 到达后覆盖时不会跳动。短间隔让文本平滑增长，而不是整句一坨蹦出。
        _stream_text(meta_answer, on_delta)
        emit("finalizing")
        return answer

    backend = index if index is not None else LocalBackend(config=cfg, db_path=db,
                                                            index_dir=default_index_dir(cfg))
    qa_model = model if model is not None else _default_model(cfg)

    # 检索前的模型决策：要不要查库、用哪些词查。规划只是检索提示，不是史实来源——
    # 不进答案、不进引用校验；没有 plan 接口或调用失败都回退原句检索，不让问答挂掉。
    plan = None
    plan_fn = getattr(qa_model, "plan", None)
    if plan_fn is not None:
        try:
            plan = plan_fn(request.question)
        except Exception:  # noqa: BLE001 规划不可用是降级，不是拒答理由
            plan = None

    # 步骤 3b-1：空来源范围 = 不限制；先调用判定函数（测试与流水线共用同一口径），
    # 若将来实现过滤，必须据它决定是否收窄，不得把空集合当成「搜 0 个来源」。
    is_unrestricted(request.source_ids, request.media_types)
    emit("understanding")

    plan_note = ""
    if plan is not None and not plan.need_retrieval:
        free_fn = getattr(qa_model, "generate_free", None)
        if free_fn is not None:
            free_text = str(free_fn(request.question)).strip()
            marked = (
                "> 说明：这个问题由模型直接回答，未经知识库校验，不含可回链的引用出处。\n\n"
                f"{free_text}\n"
            )
            answer = AnswerOut(
                refusal=False, refusal_reason=None, answer=marked,
                citations=[], conflicts=[], suggestions=[], elapsed_ms=0,
                retrieved_count=0, top_score=None, threshold=tau,
                gate_note=(f"模型决策不检索：{plan.reason or '无需查询知识库'}；"
                           "模型直答、未经知识库校验"),
            )
            answer.elapsed_ms = int((time.monotonic() - started) * 1000)
            _write_logs(db, request, answer, [])
            _stream_text(marked, on_delta)
            emit("finalizing")
            return answer

    queries = (
        [q for q in (plan.search_queries if plan is not None else []) if q.strip()]
        or [request.question]
    )
    if plan is not None:
        plan_note = f"查询规划：{plan.reason or '需要检索'}；检索词：{' / '.join(queries)}；"
    hits: list[Any] = []
    seen: set[int] = set()
    for q in queries:
        for h in backend.search(q, request.top_k, rerank=False):
            if getattr(h, "claim_id", None) in seen:
                continue
            seen.add(h.claim_id)
            hits.append(h)
    # 多检索词合并后按相似度取前 N：低分候选不进提示词，避免模型被无关证据带偏。
    hits.sort(key=lambda h: (-(h.score or 0.0), getattr(h, "doc_order", 0)))
    hits = hits[:min(request.top_k, _MAX_GENERATION_HITS)]
    if plan_note:
        plan_note += f"从 {len(seen)} 条候选中按相似度保留 {len(hits)} 条；"
    emit("retrieving")
    evidence = assemble(db, hits)
    emit("evidence")
    decision = decide_refusal(GateInput(
        question=request.question,
        retrieved_count=len(hits),
        top_score=max((h.score for h in hits if h.score is not None), default=None),
        threshold=tau,
        evidence=evidence,
    ), model=qa_model)
    if decision.refuse:
        answer = AnswerOut(
            refusal=True, refusal_reason=decision.reason, answer="", citations=[],
            conflicts=[], suggestions=[], elapsed_ms=0,
            retrieved_count=decision.retrieved_count, top_score=decision.top_score,
            threshold=decision.threshold,
            gate_note=plan_note + (decision.note + "；" if decision.note else "") + gate_explanation(decision),
        )
        answer.elapsed_ms = int((time.monotonic() - started) * 1000)
        _write_logs(db, request, answer, [])
        emit("finalizing")
        return answer

    emit("generating")
    source_texts = _load_source_texts(evidence, root)
    alias_path_str = str(aliases_path) if aliases_path else None
    similarity_fn = _make_semantic_similarity(backend)

    if on_delta is None:
        # 原路径（同步 /api/ask、测试替身）：整段生成后一次性校验，行为零改动。
        draft = qa_model.generate(request.question, evidence)
        if _is_no_evidence_mark(draft):
            answer = _extractive_answer(question=request.question, hits=hits, evidence=evidence,
                               decision=decision, tau=tau)
            answer.gate_note = plan_note + answer.gate_note
            answer.elapsed_ms = int((time.monotonic() - started) * 1000)
            _write_logs(db, request, answer, [])
            emit("finalizing")
            return answer
        verified = verify_answer(
            draft, evidence, source_texts=source_texts, alias_path=alias_path_str,
            similarity_fn=similarity_fn, semantic_threshold=SEMANTIC_COS_FLOOR,
        )
        emit("verifying")
    else:
        # 流式路径：LLM 增量 → 按句切分 → 逐句三层校验 → 只推送通过的句子。
        kept_sentences: list[SentenceVerdict] = []
        dropped_sentences: list[SentenceVerdict] = []
        buffer = ""
        verifying_emitted = False
        model_no_evidence = False
        stream_started = False  # 已推过第一片后，跨句边界也要留 25ms 间隔
        streamed_parts: list[str] = []  # 预览收到的全部文本，用来判断流式是否被截断

        def verify_and_push(sentence: str) -> None:
            nonlocal verifying_emitted, model_no_evidence, stream_started
            # 模型判无证据的信号：不进引用校验（否则会被误判 no_citation 并留下审计句），
            # 只记标志，等 generate_stream 结束后统一转 no_evidence 拒答。
            if _is_no_evidence_mark(sentence):
                model_no_evidence = True
                return
            if not verifying_emitted:
                emit("verifying")
                verifying_emitted = True
            # 流式用离线 Dice 语义口径（决策记录 005 允许的降级）：不注入 similarity_fn，
            # verify_answer 回退默认 semantic_similarity + LEXICAL 阈值，零网络往返。
            # 每句调一次 embed_query 曾造成句间 ~0.9s 停顿（用户实测）；编号 + 引文逐字两层仍严格。
            # 同步 /api/ask 走另一分支，仍用向量余弦严格口径，不受影响。
            verdict = verify_answer(
                sentence, evidence, source_texts=source_texts, alias_path=alias_path_str,
            )
            kept_sentences.extend(verdict.kept)
            dropped_sentences.extend(verdict.dropped)
            # 推送 verify_answer 实际保留的句子（已 strip），与最终 answer_text 逐字同源。
            # 不能直接推原始 sentence：Markdown 列表的前导换行会被校验器 strip 掉，
            # 那会让打字机内容与 result 不一致、答案显示时突然跳动。
            for item in verdict.kept:
                _stream_text(item.sentence, on_delta, skip_leading_wait=not stream_started)
                if item.sentence:
                    stream_started = True

        def on_chunk(chunk: str) -> None:
            nonlocal buffer
            buffer += chunk
            streamed_parts.append(chunk)
            while True:
                match = _SENTENCE_END.search(buffer)
                if match is None:
                    break
                sentence = buffer[: match.end()]
                buffer = buffer[match.end() :]
                verify_and_push(sentence)

        full_draft = qa_model.generate_stream(request.question, evidence, on_chunk)
        if buffer.strip():
            verify_and_push(buffer)  # 末句可能没有句末标点
        if model_no_evidence:
            # 整段判无证据：丢弃流式期间可能已推的句子，改用抽取式回答。
            # 前端拿到非 refusal 的 result 会覆盖打字机内容，不会留下半截答案。
            # 抽取句逐字来自证据，通过 on_delta 补推给界面，打字机内容与 result 同源。
            emit("verifying")
            answer = _extractive_answer(question=request.question, hits=hits, evidence=evidence,
                               decision=decision, tau=tau)
            answer.gate_note = plan_note + answer.gate_note
            # 按小片段推送整段 Markdown：拼回去与 result.answer 逐字同源，界面平滑打字机。
            _stream_text(answer.answer, on_delta)
            answer.elapsed_ms = int((time.monotonic() - started) * 1000)
            _write_logs(db, request, answer, [])
            emit("finalizing")
            return answer
        if not verifying_emitted:
            emit("verifying")
        # 流式预览可能被上游审核截断；返回值是完整文本，重新校验后作为最终答案。
        # 前端收到 result 会覆盖打字机预览，用户看到的是完整且同样经过校验的版本。
        if full_draft and "".join(streamed_parts) != full_draft:
            verified = verify_answer(
                full_draft, evidence, source_texts=source_texts, alias_path=alias_path_str,
            )
        else:
            verified = VerifiedAnswer(kept=kept_sentences, dropped=dropped_sentences)

    if verified.all_rejected:
        answer = AnswerOut(
            refusal=True, refusal_reason="all_claims_rejected", answer="", citations=[],
            conflicts=[], suggestions=[], elapsed_ms=0,
            retrieved_count=len(hits), top_score=decision.top_score, threshold=tau,
            gate_note=plan_note + "证据存在但逐句引用校验后无保留句",
        )
        answer.elapsed_ms = int((time.monotonic() - started) * 1000)
        _write_logs(db, request, answer, verified.dropped)
        emit("finalizing")
        return answer

    citations: list[Citation] = []
    for item in verified.kept:
        if item.citation is not None:
            citations.append(item.citation)
    answer = AnswerOut(
        refusal=False, refusal_reason=None, answer=verified.answer_text,
        citations=citations, conflicts=_conflicts_for(db, evidence),
        suggestions=[], elapsed_ms=0,
        retrieved_count=len(hits), top_score=decision.top_score, threshold=tau,
        gate_note=plan_note + decision.note,
    )
    answer.elapsed_ms = int((time.monotonic() - started) * 1000)
    _write_logs(db, request, answer, verified.kept + verified.dropped)
    emit("finalizing")
    return answer


def _default_model(cfg: Any) -> Any:
    from app.qa.llm import build_qa_model
    return build_qa_model(cfg)
