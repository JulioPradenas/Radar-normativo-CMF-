from radar_cmf.extraction.obligations import ExtractedObligaciones, build_obligations_input, extract_obligations
from radar_cmf.llm.client import FakeLlm
from radar_cmf.models import Chunk, Obligacion


def chunk(norma_id: str, n: int, text: str, label: str = "Artículo 1") -> Chunk:
    return Chunk(chunk_id=f"{norma_id}#{n:03d}", norma_id=norma_id, section_label=label, ordinal=n, page_start=1, text=text)


def test_build_obligations_input_truncates():
    chunks = [chunk("ley_21521", 1, "x" * 80)]
    assert len(build_obligations_input(chunks, max_chars=40)) <= 40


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


def test_extract_obligations_empty_chunks_skips_llm():
    llm = FakeLlm([])
    assert extract_obligations([], llm) == []
    assert llm.prompts == []
