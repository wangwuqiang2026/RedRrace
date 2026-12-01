"""阶段三 T3-3：三层引用校验（plan 步骤 4：编号 / 逐字 / 语义一致）。

防的是「张冠李戴」：答案语气专业、格式完整、句末带 [n]，但 [n] 指向的证据根本没说这件事。
三层任一层不过就剔除该句；全部剔除时由流水线转 `all_claims_rejected` 拒答（步骤 5b-2）。
校验结果同时供 `audit_logs` 落盘（plan 接口约定的 VerifiedAnswer）。

第三层从「subject 字面包含」改为「语义相似度」：事件/主题型 subject（如「马克思主义在中国的传播」）
不会出现在照抄原文的句子里，字面包含会误杀真正有据的回答（qa_logs log_id=47 实测）。默认离线口径
为 jieba 词级 Dice（零网络、可复现），生产路径由 pipeline 注入基于向量余弦的 similarity_fn。
但语义分数单独用会误杀照抄原文的正确句（log_id=61：cos=0.46 < 0.50），也挡不住张冠李戴
（同侧 cos 高达 0.79），故增设「答案句事实词覆盖率」高置信直通门，只有覆盖率与语义分数都不达标才剔除。

归一口径只有一份：`retrieval.textmatch.normalize_title/normalize_text`（规范 6.9）。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from app.qa.constants import EVIDENCE_COVERAGE_FLOOR, SEMANTIC_LEXICAL_FLOOR
from app.qa.evidence import Evidence
from app.qa.schemas import Citation
from app.retrieval.textmatch import contains_fact, normalize_title

_SENTENCE_SPLIT = re.compile(r"(?<=[。！？])")
_REF = re.compile(r"\[(\d+)\]")

# 第三层的比较文本专用清洗：模型按提示词生成的 Markdown 结构与自造的字段标签
# 不是史实，不能进事实词覆盖率的分母（实测 log_id=143：「**直接原因**：」占 1/3
# 的分母，把 coverage 0.99 的有据句压到 0.67，整条回答被误判「知识库未收录」）。
# 只影响比较用的副本，不动 `sentence` 本身——输出仍保留标记供前端渲染、供审计留痕。
_FIELD_LABEL = re.compile(r"\*\*[^*]+\*\*[：:]")
_MD_HEADING = re.compile(r"^\s*#{1,6}\s+[^\n]*$", re.MULTILINE)
_MD_BULLET = re.compile(r"^\s*[-*>]\s+", re.MULTILINE)
_MD_RESIDUAL = re.compile(r"\*\*|`")


def _compare_text(fragment: str) -> str:
    """剥掉 Markdown 结构，只留用于史实比对的正文。"""
    text = _MD_HEADING.sub("", fragment)
    text = _FIELD_LABEL.sub("", text)
    text = _MD_BULLET.sub("", text)
    text = _MD_RESIDUAL.sub("", text)
    return re.sub(r"\s+", " ", text).strip(" ：:，,。；;、\n")


def _cited_segments(sentence: str) -> dict[int, str]:
    """按引用标记切句：每段事实只归它紧跟着的那个 [n] 所有。

    一句引多条证据时，整句里属于别条证据的事实不该算进本条的覆盖率分母
    （实测 log_id=143 的地点句：整句对 [2] 的 coverage 0.64，按片段算两段都是 1.0）。
    """
    grouped: dict[int, list[str]] = {}
    for text, index in re.findall(r"([^\[\]]*?)\[(\d+)\]", sentence):
        body = _compare_text(text)
        if body:
            grouped.setdefault(int(index), []).append(body)
    return {index: " ".join(parts) for index, parts in grouped.items()}


class Verdict(str, Enum):
    """一句的校验裁定（写入 audit_logs.verdict 的 kept/dropped 与 reason）。"""

    KEPT = "kept"
    NO_CITATION = "no_citation"
    BAD_INDEX = "bad_index"
    QUOTE_NOT_FOUND = "quote_not_found"
    SUBJECT_MISMATCH = "subject_mismatch"


@dataclass(frozen=True)
class SentenceVerdict:
    sentence: str
    verdict: Verdict
    reason: str
    citation_indexes: list[int] = field(default_factory=list)
    citation: Citation | None = None


@dataclass(frozen=True)
class VerifiedAnswer:
    kept: list[SentenceVerdict]
    dropped: list[SentenceVerdict]

    @property
    def all_rejected(self) -> bool:
        return bool(self.dropped) and not self.kept

    @property
    def answer_text(self) -> str:
        return "".join(item.sentence for item in self.kept)


def semantic_similarity(
    text_a: str,
    text_b: str,
    *,
    aliases: dict[str, list[str]] | None = None,
) -> float:
    """两段文本的语义相似度（默认离线口径：jieba 词级 Dice + 别名归一）。

    为什么不是字面包含：事件/主题型 subject（如「马克思主义在中国的传播」）根本不会出现在
    照抄原文的句子里，字面包含会把真正有据的回答全部误杀；词级相似允许词序变化与部分换说法，
    离线可复现、零网络依赖，作为向量余弦不可用时的兜底与测试基准。生产路径由调用方注入
    `similarity_fn`（基于检索阶段已缓存的证据向量算 cos，真语义），本函数只在未提供或返回
    None 时启用。

    别名归一沿用 `aliases.yml` 的「key=规范词、value=别名词形」结构，把 value 里的词形替换成
    key 后再分词，避免「省立第一师范学校」与「省立一师」被判为两个主体。
    """
    import jieba

    def normalized_tokens(text: str) -> set[str]:
        for canonical, names in (aliases or {}).items():
            for name in [canonical, *(names or [])]:
                if name and str(name) in text:
                    text = text.replace(str(name), str(canonical))
        # 标点不作为有效词：jieba 会把「。，：」切成独立 token，它们与语义无关却随语料的
        # 标点密度改变分母（同一对文本带标点时 Dice 0.533、剔除后 0.545）。沿用
        # normalize_title 的「只留字母数字汉字」口径（规范 6.9），与全仓文本比较一致。
        return {word for word in jieba.lcut(text) if normalize_title(word)}

    tokens_a, tokens_b = normalized_tokens(text_a), normalized_tokens(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    return 2 * len(tokens_a & tokens_b) / (len(tokens_a) + len(tokens_b))


def evidence_coverage(
    sentence: str,
    evidence: Evidence,
    *,
    aliases: dict[str, list[str]] | None = None,
) -> float:
    """答案句里的事实词有多大比例能在被引证据里找到（不对称覆盖：短句 → 长证据）。

    为什么不能只靠对称相似度：`semantic_similarity` 的 Dice 与生产向量余弦都实测分不开
    「照抄证据的正确句」和「张冠李戴句」——qa_logs log_id=61 的正确句 cos=0.46、Dice=0.53
    双双低于阈值被误杀，而「复旦大学于一九二五年创设」对着「某校于一九二五年创设」这种
    张冠李戴，Dice=0.545、同侧 cos=0.794，反而比正确句还高。不对称覆盖率下两者是
    0.80 与 0.67，才有可分性；只统计长度 >1 的词，滤掉「的/等/被」这类虚词。

    本函数只回答「答案句的事实有没有出处」，不回答「两句话是否表达同一件事」，所以它是
    `verify_answer` 第三层的高置信直通门，不取代语义相似判据。
    """
    import jieba

    body = _REF.sub("", sentence)

    def tokens(text: str) -> set[str]:
        for canonical, names in (aliases or {}).items():
            for name in [canonical, *(names or [])]:
                if name and str(name) in text:
                    text = text.replace(str(name), str(canonical))
        return {word for word in jieba.lcut(text) if normalize_title(word) and len(word) > 1}

    sentence_tokens = tokens(body)
    if not sentence_tokens:
        return 0.0
    return len(sentence_tokens & tokens(evidence.reference_text)) / len(sentence_tokens)


def _make_citation(index: int, e: Evidence) -> Citation:
    """由证据组装出一条 Citation（verified 由调用方在通过校验后置 True）。"""
    return Citation(
        index=index,
        claim=e.subject if not e.predicate else f"{e.subject}·{e.predicate}：{e.value}",
        locator=e.locator,
        source=e.source,
        verified=True,
    )


def verify_answer(
    draft: str,
    evidence: list[Evidence],
    *,
    source_texts: dict[int, str] | None = None,
    aliases: dict[str, list[str]] | None = None,
    alias_path: str | Path | None = None,
    similarity_fn: Callable[[str, Evidence], float | None] | None = None,
    semantic_threshold: float = SEMANTIC_LEXICAL_FLOOR,
) -> VerifiedAnswer:
    """逐句校验草稿答案，返回保留与剔除的裁定。

    `source_texts`（可选）：**claim_id** → 解析原文全文（不是引用序号 [n]——真实语料 claim_id 可达三位数，
    用引用号查会全查不到，smoke 实测过），用于第二层「引文逐字定位」；
    `None` 表示引文来自条目表本身、以其自证；显式传空 dict 表示「无原文可核」，按未通过处理（4.12）。
    `aliases` / `alias_path`：第三层语义相似用的别名表（形如 `{"省立一师": ["省立第一师范学校"]}`）。
    `similarity_fn`：第三层的可注入语义打分器，签名 `(句子正文, 证据) -> 分数 | None`。生产路径传
    向量余弦（真语义）；返回 `None` 表示稠密通道不可用，回退 `semantic_similarity` 的离线口径。
    `semantic_threshold`：与 `similarity_fn` 配套的分数下限；用离线口径时保持默认值。
    """
    by_index = {i + 1: e for i, e in enumerate(evidence)}
    alias_map = dict(aliases or {})
    if alias_path is not None:
        import yaml

        loaded = yaml.safe_load(Path(alias_path).read_text(encoding="utf-8")) or {}
        for key, value in loaded.items():
            alias_map.setdefault(str(key), list(value or []))

    kept: list[SentenceVerdict] = []
    dropped: list[SentenceVerdict] = []
    for raw in _SENTENCE_SPLIT.split(draft):
        sentence = raw.strip()
        if not sentence:
            continue
        # Markdown 块换行不能被 strip 吞掉：按句号切句后，下一句开头可能是 `### 标题` /
        # `- 列表` / `> 引文`，这些是块起始标记，补回前导换行才能渲染成分层结构。
        # 只影响排版，不进任何史实校验（下面的校验都用 sentence 的 strip 后内容）。
        if sentence.startswith(("### ", "- ", "> ")) and raw[:1].isspace():
            sentence = "\n" + sentence
        refs = [int(x) for x in _REF.findall(sentence)]
        if not refs:
            dropped.append(SentenceVerdict(sentence, Verdict.NO_CITATION, "结论句没有引用编号"))
            continue
        if any(r not in by_index for r in refs):
            bad = [r for r in refs if r not in by_index]
            dropped.append(SentenceVerdict(sentence, Verdict.BAD_INDEX, f"引用编号不存在于本次证据集：{bad}"))
            continue
        # 第二层 + 第三层：每个被引用的证据都要过，任一不过即剔除整句。
        segments = _cited_segments(sentence)
        failure: Verdict | None = None
        reason = ""
        for r in refs:
            e = by_index[r]
            if source_texts is not None:
                # 键是 claim_id（pipeline 按 claim_id 现算并装入），不是引用序号 r（smoke 实测错位）。
                # 混合来源下部分证据没有解析原文（如导入的 X 系列）：这类证据回退到条目自身引文
                # 自证，跳过逐字定位；只有确实提供了原文的证据才做严格逐字校验（qa_logs log_id=51）。
                if not source_texts:
                    # 显式空 dict = 无原文可核，按未通过处理（4.12）。
                    failure, reason = Verdict.QUOTE_NOT_FOUND, f"[{r}] 无解析原文可核，引文未能逐字定位"
                    break
                if e.claim_id in source_texts:
                    original = source_texts[e.claim_id]
                    if not original or not contains_fact(original, e.quote):
                        failure, reason = Verdict.QUOTE_NOT_FOUND, f"[{r}] 引文未能在解析原文中逐字定位"
                        break
            # 第三层：只拿该引用对应的事实片段与被引证据比对，不再要求 subject 字面出现。
            # 剥掉 Markdown 结构与模型自造字段标签（比较副本，不动输出句）；片段为空时
            # 回退到去引用标记的整句，避免孤立的 [n] 绕过校验。比较对象是证据全文
            # （主体+谓词+取值+引文），主题型 subject 的照抄回答因此能建立语义关联。
            sentence_body = segments.get(r) or _compare_text(_REF.sub("", sentence))
            coverage = evidence_coverage(sentence_body, e, aliases=alias_map)
            # 高置信直通：事实词几乎全部命中被引证据时，语义分数再低也放行（log_id=61：
            # 照抄原文的正确句 cos=0.46 也该过）。判定是短路的——coverage 达标时 score
            # 无论多少都不改变结果，故此时**不计算** score，省掉生产路径一次 ~600ms 的
            # embedding 网络往返（口径完全不变：跳过的分数不参与任何裁定）。
            if coverage >= EVIDENCE_COVERAGE_FLOOR:
                continue
            # 低覆盖才需要语义分数兜底（张冠李戴句的 coverage 也不高，靠它把关）。
            score = similarity_fn(sentence_body, e) if similarity_fn is not None else None
            if score is None:
                score = semantic_similarity(sentence_body, e.reference_text, aliases=alias_map)
            if score < semantic_threshold:
                failure, reason = Verdict.SUBJECT_MISMATCH, (
                    f"[{r}] 答案与条目语义相似度 {score:.2f} 低于 {semantic_threshold:.2f}，"
                    f"事实覆盖 {coverage:.2f} 低于 {EVIDENCE_COVERAGE_FLOOR:.2f}"
                )
                break
        if failure is not None:
            dropped.append(SentenceVerdict(sentence, failure, reason))
            continue
        citation = _make_citation(refs[0], by_index[refs[0]])
        kept.append(SentenceVerdict(sentence, Verdict.KEPT, "三层校验通过", refs, citation))
    return VerifiedAnswer(kept=kept, dropped=dropped)
