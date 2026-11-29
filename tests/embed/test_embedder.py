import numpy as np
import pandas as pd
import pytest

from radar_cmf.embed.embedder import FakeEmbedder, embed_chunks
from radar_cmf.models import Chunk


class CountingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.texts_embedded = 0

    def embed(self, texts, task_type="RETRIEVAL_DOCUMENT"):
        self.texts_embedded += len(texts)
        return super().embed(texts, task_type)


def make_chunk(ordinal: int, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"ncg_1_2026#{ordinal:03d}",
        norma_id="ncg_1_2026",
        section_label=f"Artículo {ordinal}",
        ordinal=ordinal,
        page_start=1,
        text=text,
    )


def test_fake_embedder_deterministic_and_normalized():
    embedder = FakeEmbedder()
    first, second = embedder.embed(["capital mínimo", "capital mínimo"])
    assert first == second
    assert len(first) == 16
    assert np.linalg.norm(first) == pytest.approx(1.0)
    assert embedder.embed(["otro texto"])[0] != first


def test_embed_chunks_uses_cache(tmp_path):
    cache_path = tmp_path / "embeddings.parquet"
    chunks = [make_chunk(1, "uno"), make_chunk(2, "dos")]
    embedder = CountingEmbedder()

    first = embed_chunks(chunks, embedder, cache_path)
    assert embedder.texts_embedded == 2
    assert list(first.columns) == ["chunk_id", "text_sha256", "embedding"]

    embed_chunks(chunks, embedder, cache_path)
    assert embedder.texts_embedded == 2

    changed = [make_chunk(1, "uno"), make_chunk(2, "dos modificado")]
    result = embed_chunks(changed, embedder, cache_path)
    assert embedder.texts_embedded == 3
    assert list(result["chunk_id"]) == ["ncg_1_2026#001", "ncg_1_2026#002"]


def test_embed_chunks_saves_progress_when_embedder_fails(tmp_path):
    class FlakyEmbedder(CountingEmbedder):
        def embed(self, texts, task_type="RETRIEVAL_DOCUMENT"):
            if self.texts_embedded >= 2:
                raise RuntimeError("cuota agotada")
            return super().embed(texts, task_type)

    cache_path = tmp_path / "embeddings.parquet"
    chunks = [make_chunk(n, f"texto {n}") for n in range(1, 5)]
    with pytest.raises(RuntimeError):
        embed_chunks(chunks, FlakyEmbedder(), cache_path, batch_size=2)
    assert len(pd.read_parquet(cache_path)) == 2

    resumed = CountingEmbedder()
    embed_chunks(chunks, resumed, cache_path, batch_size=2)
    assert resumed.texts_embedded == 2
