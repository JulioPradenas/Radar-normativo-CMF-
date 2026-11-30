from pathlib import Path

from radar_cmf.extraction.obligations import ExtractedObligaciones, build_obligations_input, extract_obligations
from radar_cmf.ingest.leychile import parse_ley_xml
from radar_cmf.llm.client import FakeLlm
from radar_cmf.models import Chunk, Obligacion


def chunk(norma_id: str, n: int, text: str, label: str = "Artículo 1") -> Chunk:
    return Chunk(chunk_id=f"{norma_id}#{n:03d}", norma_id=norma_id, section_label=label, ordinal=n, page_start=1, text=text)


def test_build_obligations_input_truncates():
    chunks = [chunk("ley_21521", 1, "x" * 80)]
    assert len(build_obligations_input(chunks, max_chars=40)) <= 40


def test_skips_oversized_article_and_keeps_earlier_duty():
    chunks = [
        chunk("ley_21521", 1, "El solicitante deberá contar con autorización.", "Artículo 7"),
        chunk("ley_21521", 2, "La Comisión deberá pronunciarse en seis meses.", "Artículo 19"),
        chunk("ley_21521", 3, "deberá " + "x" * 9000, "Artículo 37"),
    ]
    text = build_obligations_input(chunks, max_chars=12000)
    assert "[section_label=Artículo 7]" in text
    assert "[section_label=Artículo 19]" in text
    assert "[section_label=Artículo 37]" not in text


def test_extract_obligations_stamps_norma_id():
    predicted = ExtractedObligaciones(
        obligaciones=[Obligacion(norma_id="", section_label="Artículo 19", sujeto="La Comisión", deber="pronunciarse", plazo="seis meses")]
    )
    llm = FakeLlm([predicted])
    result = extract_obligations([chunk("ley_21521", 1, "La Comisión deberá pronunciarse en seis meses.", "Artículo 19")], llm)
    assert result == [
        Obligacion(norma_id="ley_21521", section_label="Artículo 19", sujeto="La Comisión", deber="pronunciarse", plazo="seis meses")
    ]
    assert "Artículo 19" in llm.prompts[0]


def test_input_prioritizes_duty_article_over_leading_filler():
    chunks = [
        chunk("ley_21521", 1, "x" * 8000, "Artículo 1"),
        chunk("ley_21521", 2, "La Comisión deberá pronunciarse en seis meses.", "Artículo 19 (parte 2)"),
    ]
    text = build_obligations_input(chunks, max_chars=400)
    assert "[section_label=Artículo 19]" in text and "seis meses" in text
    assert "[section_label=Artículo 1]" not in text


def test_ley_fixture_window_covers_golden_articles():
    chunks = parse_ley_xml((Path(__file__).parent.parent / "fixtures" / "leychile_21521.xml").read_text(encoding="utf-8"), "ley_21521")
    text = build_obligations_input(chunks)
    for label in ("Artículo 7", "Artículo 9", "Artículo 12", "Artículo 19", "Artículo 20", "Artículo tercero"):
        assert f"[section_label={label}]" in text, label


def test_extract_obligations_empty_chunks_skips_llm():
    llm = FakeLlm([])
    assert extract_obligations([], llm) == []
    assert llm.prompts == []
