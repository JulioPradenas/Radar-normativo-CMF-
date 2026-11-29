from collections.abc import Callable
from typing import Literal, Protocol

from radar_cmf.models import ScoredChunk


class Bm25Searcher(Protocol):
    def search(self, query: str, k: int) -> list[ScoredChunk]: ...


def rrf_fuse(rankings: list[list[ScoredChunk]], k: int = 60) -> list[ScoredChunk]:
    """Reciprocal rank fusion: score = sum of 1 / (k + rank) over the lists (rank is 1-indexed); duplicates collapse by chunk_id."""
    scores: dict[str, float] = {}
    chunks: dict[str, ScoredChunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1 / (k + rank)
            chunks.setdefault(chunk.chunk_id, chunk)
    ordered = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)
    return [chunks[chunk_id].model_copy(update={"score": scores[chunk_id]}) for chunk_id in ordered]


class HybridRetriever:
    def __init__(
        self,
        bm25: Bm25Searcher,
        vector_fn: Callable[[str, int], list[ScoredChunk]],
        mode: Literal["bm25", "vector", "hybrid"] = "hybrid",
        candidates: int = 30,
    ) -> None:
        self.bm25 = bm25
        self.vector_fn = vector_fn
        self.mode = mode
        self.candidates = candidates

    def search(self, query: str, top_k: int = 8) -> list[ScoredChunk]:
        if self.mode == "bm25":
            return self.bm25.search(query, top_k)
        if self.mode == "vector":
            return self.vector_fn(query, top_k)
        rankings = [self.bm25.search(query, self.candidates), self.vector_fn(query, self.candidates)]
        return rrf_fuse(rankings)[:top_k]
