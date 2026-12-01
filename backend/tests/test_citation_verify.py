"""阶段三 T3-3：三层引用校验（plan 步骤 4：编号 / 逐字 / 语义一致）。

任一句不通过即从答案剔除；引用全被剔除则由流水线转拒答（步骤 4 末段）。
共用 `retrieval.textmatch` 的归一口径，不在本模块重写一套（规范 6.9）。
第三层默认用 jieba 词级 Dice（离线可复现），生产路径由 pipeline 注入向量余弦。
"""

from __future__ import annotations

from app.qa.citation import Verdict, verify_answer
from app.qa.evidence import Evidence
from app.qa.schemas import Locator, SourceOut


def source(sid="S001"):
    return SourceOut(
        source_id=sid, title="校史", publisher="人民出版社", publish_date="1985",
        url_or_path="data/raw/articles/S001.html", access_date="2026-11-13",
        license_note="公开", corpus_tier="核心", media_type="文章",
    )


def ev(claim_id=1, subject="某校", quote="该校于一九二五年创设", sid="S001", **over):
    payload = {
        "claim_id": claim_id, "card_id": claim_id, "source_id": sid, "subject": subject,
        "predicate": "创设时间", "value": "一九二五年", "quote": quote, "score": 0.8,
        "source": source(sid), "locator": Locator(quote=quote, heading_path=["沿革"]),
    }
    payload.update(over)
    return Evidence(**payload)


# ── 第一层：编号合法性 ────────────────────────────────────────────────────────────────
def test_sentence_with_unknown_reference_number_is_dropped():
    """答案里标了 [9] 但证据集只有 [1] → 剔除（防张冠李戴第一层）。"""
    result = verify_answer("某校于一九二五年创设[9]。", [ev()])
    assert result.kept == []
    assert len(result.dropped) == 1
    assert result.dropped[0].verdict is Verdict.BAD_INDEX


def test_sentence_without_reference_is_dropped():
    """没有编号的结论句不可校验，一律剔除（不得让模型凭空断言）。"""
    result = verify_answer("某校于一九二五年创设。", [ev()])
    assert result.dropped[0].verdict is Verdict.NO_CITATION


def test_valid_reference_is_kept():
    result = verify_answer("某校于一九二五年创设[1]。", [ev()])
    assert len(result.kept) == 1
    assert result.kept[0].sentence == "某校于一九二五年创设[1]。"
    assert result.kept[0].citation_indexes == [1]


# ── 第二层：逐字定位 ──────────────────────────────────────────────────────────────────
def test_quote_must_be_found_in_source_text_after_normalization():
    """证据引文必须能在解析原文中逐字命中（忽略空白与全半角），否则该引用未通过。"""
    e = ev(quote="该校于一九二五年创设")
    # 原文里是全角数字 + 插入空白，归一后应与引文一致
    original = "该校 于 一九二五年创设"
    assert verify_answer("某校于一九二五年创设[1]。", [e], source_texts={1: original}).kept
    wrong = verify_answer("某校于一九二五年创设[1]。", [e], source_texts={1: "完全无关的原文"})
    assert wrong.dropped[0].verdict is Verdict.QUOTE_NOT_FOUND


def test_missing_source_text_fails_closed():
    """没有原文可核（source_texts 缺该条）时按未通过处理，不得默认放行。"""
    result = verify_answer("某校于一九二五年创设[1]。", [ev()], source_texts={})
    assert result.dropped[0].verdict is Verdict.QUOTE_NOT_FOUND


def test_mixed_sources_without_parsed_text_fall_back_to_claim_self_evidence():
    """混合来源不得误杀：部分证据有解析原文、部分没有。

    真实事故（qa_logs log_id=51「二七惨案是什么」）：8 条命中里混有 S 系列（有 parsed 原文）
    与 X 系列（无 parsed 原文）。旧实现对没有原文的证据执行 `not original` 判引文丢失，
    把答案句全部剔除；这类证据应回退到条目自身的引文自证。
    """
    with_original = ev(claim_id=1, subject="甲校", quote="甲校于一九二五年创设")
    without_original = ev(claim_id=2, subject="乙校", quote="乙校于一九三〇年创设", sid="X0007")
    result = verify_answer(
        "甲校于一九二五年创设[1]，乙校于一九三〇年创设[2]。",
        [with_original, without_original],
        source_texts={1: "甲校于一九二五年创设（原文）"},
    )
    assert not result.dropped, f"无解析原文的证据应回退条目自证，实际被剔除：{result.dropped}"
    assert len(result.kept) == 1


def test_high_coverage_skips_embedding_similarity_call():
    """高事实覆盖句（照抄证据）走高置信直通，不必触发昂贵的语义打分网络请求。

    性能回归：生产 similarity_fn 每调用一次就是一次 ~600ms 的 embedding 网络往返。
    判定 `coverage >= 0.75` 时 score 不参与结果，故此时跳过计算口径完全不变。
    """
    quote = "该校于一九二五年创设"
    e = ev(quote=quote)
    calls: list[str] = []

    def spy(sentence: str, evidence) -> float:
        calls.append(sentence)
        return 0.0  # 故意返回极低分：高 coverage 时应被直通门放行，根本不看它

    # 句子事实词全部来自证据原文 → coverage=1.0 ≥ 0.75
    result = verify_answer(f"{quote}[1]。", [e], similarity_fn=spy)
    assert len(result.kept) == 1, f"高覆盖句应放行，实际 {result.dropped}"
    assert calls == [], f"高覆盖句不应触发语义打分（embedding 网络请求），实际调用 {calls}"


def test_low_coverage_still_uses_embedding_similarity_call():
    """低覆盖句必须触发语义打分（不能为了提速而漏掉真实性校验）。"""
    calls: list[str] = []

    def spy(sentence: str, evidence) -> float:
        calls.append(sentence)
        return 0.9  # 高语义分 → 与低 coverage 组合仍放行

    # 句子与证据原文几乎无事实词重合 → coverage 很低，必须查 score
    result = verify_answer("完全不同的一场活动在别处举行[1]。", [ev(quote="该校于一九二五年创设")], similarity_fn=spy)
    assert len(result.kept) == 1, f"语义高分应放行，实际 {result.dropped}"
    assert len(calls) == 1, f"低覆盖句应触发语义打分，实际调用 {calls}"


def test_source_texts_keyed_by_claim_id_not_reference_index():
    """source_texts 的键是 claim_id（pipeline 按 claim_id 现算），不是引用序号 [n]（smoke 实测缺口）。

    真实语料里 claim_id=150 但它是第 [1] 条证据；旧实现用 `source_texts.get(1)` 查，查不到 →
    引文逐字定位误判、真模型答案全被剔除。
    """
    evidence = [ev(claim_id=150, quote="自1934年10月起各路红军开启战略大转移。", subject="各路红军")]
    result = verify_answer(
        "各路红军自1934年10月起开启战略大转移[1]。", evidence,
        source_texts={150: "原文：自1934年10月起各路红军开启战略大转移。结尾"},
    )
    assert len(result.kept) == 1, f"按 claim_id 取原文应通过，实际 {result.dropped}"


# ── 第三层：语义一致 ──────────────────────────────────────────────────────────────────
def test_subject_mismatch_is_dropped():
    """答案与证据语义不一致（讲甲却引乙）→ 剔除。"""
    result = verify_answer("复旦大学于一九二五年创设[1]。", [ev(subject="某校")], source_texts={1: "该校于一九二五年创设"})
    assert result.dropped[0].verdict is Verdict.SUBJECT_MISMATCH


def test_theme_subject_quote_is_kept():
    """主题型 subject 照抄原文应通过：句子无需字面包含 subject（qa_logs log_id=47 回归）。

    旧实现要求 subject 字面出现在句子里，「十月革命一声炮响……」因缺
    「马克思主义在中国的传播」被误杀，导致整题拒答。语义相似下该句与证据全文
    高度相关，应保留。
    """
    e = ev(
        claim_id=246, subject="马克思主义在中国的传播", predicate="主要内容",
        value="十月革命一声炮响，为中国送来了马克思列宁主义。",
        quote="十月革命一声炮响，为中国送来了马克思列宁主义。",
    )
    result = verify_answer("十月革命一声炮响，为中国送来了马克思列宁主义[1]。", [e])
    assert len(result.kept) == 1 and not result.dropped


def test_injected_semantic_score_and_offline_fallback():
    """注入的 similarity_fn 参与判定；返回 None 时回退离线词级口径，不静默放行。"""
    e = ev()
    low = verify_answer(
        "任意句子[1]。", [e], similarity_fn=lambda s, evd: 0.1, semantic_threshold=0.5,
    )
    assert low.dropped[0].verdict is Verdict.SUBJECT_MISMATCH
    fallback = verify_answer("某校于一九二五年创设[1]。", [e], similarity_fn=lambda s, evd: None)
    assert len(fallback.kept) == 1


def test_alias_subject_is_accepted():
    """别名表参与归一：旧校名与现校名指同一主体时通过（别名来自 aliases.yml）。"""
    e = ev(subject="省立第一师范学校")
    result = verify_answer(
        "省立一师于一九二五年创设[1]。", [e],
        source_texts={1: "该校于一九二五年创设"}, aliases={"省立一师": ["省立第一师范学校"]},
    )
    assert len(result.kept) == 1


# ── 汇总：全部剔除由流水线转拒答（这里只给信号）──────────────────────────────────────
def test_all_dropped_signals_refusal():
    result = verify_answer("未收录人物的事情[1]。", [ev()], source_texts={1: "无关原文"})
    assert result.all_rejected is True and result.kept == []


def test_partial_keep_does_not_signal_refusal():
    result = verify_answer("某校于一九二五年创设[1]。凭空断言[2]。", [ev()], source_texts={1: "该校于一九二五年创设"})
    assert result.all_rejected is False and len(result.kept) == 1 and len(result.dropped) == 1


def test_kept_citations_are_marked_verified():
    """保留句子引用的 Citation 必须 verified=True（未通过的不会出现）。"""
    result = verify_answer("某校于一九二五年创设[1]。", [ev()], source_texts={1: "该校于一九二五年创设"})
    assert result.kept[0].citation.verified is True


def test_verbatim_fact_sentence_kept_when_cosine_is_below_threshold():
    """qa_logs log_id=61 回归：逐字照抄证据的事实句不应被跨侧余弦误杀。

    实测：句子与 claim 267 的 query->document 余弦只有 0.4644（同侧 0.5649），
    低于生产阈值 0.50，旧实现把唯一答案句剔除 → 整题 `all_claims_rejected` 拒答。
    该句 8 个实词中 6 个能在证据里逐字命中（事实覆盖 0.80），应保留。
    """
    e = ev(
        claim_id=267, subject="抗美援朝、保家卫国", predicate="主要内容",
        value="战争中涌现出30多万名英雄功臣和近6000个功臣集体，杨根思、黄继光、邱少云、罗盛教等被祖国人民称为“最可爱的人”。",
        quote="战争中涌现出30多万名英雄功臣和近6000个功臣集体，杨根思、黄继光、邱少云、罗盛教等被祖国人民称为“最可爱的人”。",
    )
    result = verify_answer(
        "根据证据，杨根思、黄继光、邱少云、罗盛教等被祖国人民称为“最可爱的人”[2]。",
        [ev(claim_id=1, subject="无关条目"), e],
        similarity_fn=lambda s, evd: 0.46 if evd.claim_id == 267 else 0.1,
        semantic_threshold=0.50,
    )
    assert len(result.kept) == 1, f"逐字有据的句子不应被剔除：{result.dropped}"
    assert result.kept[0].citation_indexes == [2]
