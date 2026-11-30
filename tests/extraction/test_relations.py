from radar_cmf.extraction.relations import ExtractedRelations, build_relations_input, extract_relations
from radar_cmf.llm.client import FakeLlm
from radar_cmf.models import NormaRef, PageText


def pages_of(count: int) -> list[PageText]:
    return [PageText(norma_id="ncg_1_2026", page_number=n, text=f"texto de la pagina {n}") for n in range(1, count + 1)]


def test_build_relations_input_short_pdf_no_duplicates():
    text = build_relations_input(pages_of(4))
    assert all(text.count(f"texto de la pagina {n}") == 1 for n in range(1, 5))


def test_build_relations_input_long_pdf_keeps_first_three_and_last_two():
    text = build_relations_input(pages_of(10))
    kept = [n for n in range(1, 11) if f"texto de la pagina {n}\n" in text + "\n"]
    assert kept == [1, 2, 3, 9, 10]


def test_build_relations_input_respects_max_chars():
    assert len(build_relations_input(pages_of(4), max_chars=40)) <= 40


def test_extract_relations_with_fake_llm():
    expected = ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=532)], deroga=[])
    llm = FakeLlm([expected])
    result = extract_relations("ncg_1_2026", pages_of(2), llm)
    assert result == expected
    assert "texto de la pagina 1" in llm.prompts[0]
