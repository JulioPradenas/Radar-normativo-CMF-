from pathlib import Path

from radar_cmf.consolidado.join import base_section_label, consolidate_articles, format_consolidado_markdown, stitch_parts
from radar_cmf.ingest.leychile import parse_ley_xml
from radar_cmf.models import Chunk, PageText
from radar_cmf.parse.chunker import WINDOW_OVERLAP, chunk_document

FIXTURE = Path(__file__).parent.parent / "fixtures" / "leychile_21521.xml"


def chunk(norma_id: str, label: str, ordinal: int, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"{norma_id}#{ordinal:03d}",
        norma_id=norma_id,
        section_label=label,
        ordinal=ordinal,
        page_start=1,
        text=text,
    )


def test_base_label_strips_parte_suffix():
    assert base_section_label("Artículo 19 (parte 2)") == "Artículo 19"
    assert base_section_label("Artículo 1") == "Artículo 1"


def test_stitch_drops_window_overlap():
    left = "a" * 1500
    right = left[-WINDOW_OVERLAP:] + "b" * 200
    assert stitch_parts([left, right]) == "a" * 1500 + "b" * 200


def test_chunker_roundtrip_recovers_article_text():
    body = " ".join(f"palabra{n}" for n in range(1, 600))[: 4000 - len("Artículo 1. ")]
    source = "Artículo 1. " + body
    chunks = chunk_document("ncg_1_2026", [PageText(norma_id="ncg_1_2026", page_number=1, text=source)])
    articles = consolidate_articles(chunks)
    assert [item.section_label for item in articles] == ["Artículo 1"]
    assert articles[0].n_parts == 3
    assert articles[0].text == source.strip()


def test_ley_21521_articulo_19_has_three_parts_and_plazo():
    chunks = parse_ley_xml(FIXTURE.read_text(encoding="utf-8"), "ley_21521")
    articles = consolidate_articles(chunks, norma_id="ley_21521", articulo="Artículo 19")
    assert len(articles) == 1
    item = articles[0]
    assert item.section_label == "Artículo 19" and item.n_parts == 3
    assert "seis meses" in item.text
    assert "(parte" not in item.section_label


def test_articles_follow_document_order_not_lexicographic():
    chunks = [
        chunk("ley_21521", "Artículo 1", 1, "uno"),
        chunk("ley_21521", "Artículo 10", 2, "diez"),
        chunk("ley_21521", "Artículo 2", 3, "dos"),
    ]
    assert [item.section_label for item in consolidate_articles(chunks)] == ["Artículo 1", "Artículo 10", "Artículo 2"]


def test_markdown_warns_not_legal_consolidation():
    text = format_consolidado_markdown(
        [consolidate_articles([chunk("ley_21521", "Artículo 1", 1, "Artículo 1.- objeto.")])[0]]
    )
    assert "ley_21521 — Artículo 1" in text and "No es texto vigente" in text
