from radar_cmf.models import Chunk
from radar_cmf.retrieval.bm25_index import Bm25Index


def make_chunk(ordinal: int, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"ncg_1_2026#{ordinal:03d}",
        norma_id="ncg_1_2026",
        section_label=f"Artículo {ordinal}",
        ordinal=ordinal,
        page_start=1,
        text=text,
    )


CHUNKS = [
    make_chunk(1, "Las modificaciones al capital mínimo deberán informarse a la Comisión."),
    make_chunk(2, "Las plataformas de financiamiento colectivo deberán inscribirse en el registro."),
    make_chunk(3, "El directorio sesionará al menos una vez al mes para revisar los estados financieros."),
]


def test_bm25_spanish_stemming():
    results = Bm25Index.build(CHUNKS).search("modificar capital", k=2)
    assert results[0].chunk_id == "ncg_1_2026#001"
    assert results[0].section_label == "Artículo 1"
    assert results[0].score > 0


def test_bm25_roundtrip_save_load(tmp_path):
    index = Bm25Index.build(CHUNKS)
    index.save(tmp_path / "bm25")
    loaded = Bm25Index.load(tmp_path / "bm25")
    assert [c.chunk_id for c in loaded.search("financiamiento colectivo", k=3)] == [
        c.chunk_id for c in index.search("financiamiento colectivo", k=3)
    ]
    assert loaded.search("financiamiento colectivo", k=1)[0].chunk_id == "ncg_1_2026#002"


def test_bm25_query_without_matches_returns_empty():
    assert Bm25Index.build(CHUNKS).search("zzzz", k=3) == []
