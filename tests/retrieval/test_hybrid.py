import pytest

from radar_cmf.models import ScoredChunk
from radar_cmf.retrieval.hybrid import HybridRetriever, rrf_fuse


def scored(name: str, score: float = 1.0) -> ScoredChunk:
    return ScoredChunk(chunk_id=name, norma_id="ncg_1_2026", section_label=name, text=name, score=score)


def test_rrf_prefers_docs_in_both_lists():
    fused = rrf_fuse([[scored("a"), scored("b")], [scored("c"), scored("b")]])
    assert fused[0].chunk_id == "b"


def test_rrf_score_value():
    fused = rrf_fuse([[scored("a"), scored("b")], [scored("c"), scored("b")]])
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 62)
    assert {c.chunk_id: c.score for c in fused}["a"] == pytest.approx(1 / 61)
    assert rrf_fuse([[scored("x")], [scored("y"), scored("x")]])[0].score == pytest.approx(1 / 61 + 1 / 62)


class StubBm25:
    def search(self, query, k):
        return [scored("a"), scored("b")]


def test_hybrid_modes():
    calls = []

    def vector_fn(query, k):
        calls.append(query)
        return [scored("c"), scored("b")]

    bm25_only = HybridRetriever(StubBm25(), vector_fn, mode="bm25").search("q")
    assert calls == []
    assert [c.chunk_id for c in bm25_only] == ["a", "b"]

    vector_only = HybridRetriever(StubBm25(), vector_fn, mode="vector").search("q")
    assert [c.chunk_id for c in vector_only] == ["c", "b"]

    hybrid = HybridRetriever(StubBm25(), vector_fn, mode="hybrid").search("q", top_k=2)
    assert hybrid[0].chunk_id == "b"
    assert len(hybrid) == 2


def test_hybrid_dedupes_chunk_ids():
    results = HybridRetriever(StubBm25(), lambda q, k: [scored("a"), scored("b")], mode="hybrid").search("q")
    assert [c.chunk_id for c in results] == ["a", "b"]
