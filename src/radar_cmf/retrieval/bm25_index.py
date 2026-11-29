import json
from pathlib import Path

import bm25s
import Stemmer

from radar_cmf.models import Chunk, ScoredChunk

STEMMER = Stemmer.Stemmer("spanish")
CHUNKS_FILE = "chunks.json"


def _tokenize(texts: list[str]):
    return bm25s.tokenize(texts, stopwords="es", stemmer=STEMMER, show_progress=False)


class Bm25Index:
    """Spanish BM25 (stemmed, stopwords removed) over chunk texts, persisted with bm25s."""

    def __init__(self, retriever: bm25s.BM25, chunks: list[dict]) -> None:
        self.retriever = retriever
        self.chunks = chunks

    @classmethod
    def build(cls, chunks: list[Chunk]) -> "Bm25Index":
        retriever = bm25s.BM25()
        retriever.index(_tokenize([chunk.text for chunk in chunks]), show_progress=False)
        return cls(retriever, [chunk.model_dump(include={"chunk_id", "norma_id", "section_label", "text"}) for chunk in chunks])

    def save(self, path: Path) -> None:
        self.retriever.save(path)
        (path / CHUNKS_FILE).write_text(json.dumps(self.chunks, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Bm25Index":
        return cls(bm25s.BM25.load(path), json.loads((path / CHUNKS_FILE).read_text(encoding="utf-8")))

    def search(self, query: str, k: int) -> list[ScoredChunk]:
        query_tokens = _tokenize([query])
        if not query_tokens.vocab or not self.chunks:
            return []
        documents, scores = self.retriever.retrieve(query_tokens, k=min(k, len(self.chunks)), show_progress=False)
        return [
            ScoredChunk(**self.chunks[index], score=float(score)) for index, score in zip(documents[0], scores[0], strict=True) if score > 0
        ]
