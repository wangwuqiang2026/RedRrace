"""语义校验的句子向量缓存：同一句正文被多个证据引用时只 embed 一次。

口径完全不变（同一向量、同一 cosine），只消除重复的 ~600ms 网络往返。
"""

from __future__ import annotations

from types import SimpleNamespace

from app.qa.pipeline import _make_semantic_similarity


class CountingEmbedder:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed_query(self, text: str):
        self.calls.append(text)
        # 固定向量，便于断言结果一致
        return SimpleNamespace(dense_available=True, vectors=[[1.0, 0.0]])


def test_same_sentence_embedded_once_across_multiple_evidence():
    """同一句对 3 条证据打分 → embed_query 只调用 1 次，分数与逐次计算一致。"""
    embedder = CountingEmbedder()
    vectors = {1: [1.0, 0.0], 2: [1.0, 0.0], 3: [1.0, 0.0]}
    backend = SimpleNamespace(
        embedder=embedder,
        vector_for_claim=lambda cid: vectors.get(cid),
    )
    score = _make_semantic_similarity(backend)
    assert score is not None

    results = [score("同一句话。", SimpleNamespace(claim_id=i)) for i in (1, 2, 3)]

    assert len(embedder.calls) == 1, f"同一句应只 embed 一次，实际 {len(embedder.calls)} 次"
    assert results == [1.0, 1.0, 1.0]


def test_different_sentences_are_embedded_separately():
    """不同句子各自 embed，缓存不能串味（否则张冠李戴句会拿到错误分数）。"""
    embedder = CountingEmbedder()
    backend = SimpleNamespace(embedder=embedder, vector_for_claim=lambda cid: [1.0, 0.0])
    score = _make_semantic_similarity(backend)
    assert score is not None

    score("第一句。", SimpleNamespace(claim_id=1))
    score("第二句。", SimpleNamespace(claim_id=1))

    assert embedder.calls == ["第一句。", "第二句。"]
