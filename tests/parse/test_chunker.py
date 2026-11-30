from radar_cmf.models import PageText
from radar_cmf.parse.chunker import MAX_CHUNK_CHARS, WINDOW_CHARS, WINDOW_OVERLAP, chunk_document


def pages_of(*texts: str) -> list[PageText]:
    return [PageText(norma_id="ncg_1_2026", page_number=number, text=text) for number, text in enumerate(texts, start=1)]


def labels(chunks) -> list[str]:
    return [chunk.section_label for chunk in chunks]


def test_splits_on_articulo_headings():
    text = "Encabezado de la norma\nARTICULO 1°.- Primero.\nArtículo 2. Segundo.\nArtículo único transitorio. Tercero."
    chunks = chunk_document("ncg_1_2026", pages_of(text))
    assert labels(chunks) == ["Encabezado", "Artículo 1", "Artículo 2", "Artículo único transitorio"]
    assert [chunk.chunk_id for chunk in chunks] == [f"ncg_1_2026#{n:03d}" for n in range(1, 5)]
    assert all(chunk.norma_id == "ncg_1_2026" for chunk in chunks)


def test_prose_mentioning_an_articulo_is_not_a_heading():
    text = "Artículo 1. Objeto.\nsegún lo dispuesto en el\nartículo 5 de la ley, se aplicará."
    assert labels(chunk_document("ncg_1_2026", pages_of(text))) == ["Artículo 1"]


def test_splits_on_roman_sections():
    text = "I. INTRODUCCIÓN\nTexto uno.\nII. NORMAS\nTexto dos."
    assert labels(chunk_document("ncg_1_2026", pages_of(text))) == ["Sección I", "Sección II"]


def test_long_section_split_with_overlap():
    body = " ".join(f"palabra{n}" for n in range(1, 600))[: 4000 - len("Artículo 1. ")]
    chunks = chunk_document("ncg_1_2026", pages_of("Artículo 1. " + body))
    assert labels(chunks) == ["Artículo 1 (parte 1)", "Artículo 1 (parte 2)", "Artículo 1 (parte 3)"]
    assert all(len(chunk.text) <= WINDOW_CHARS for chunk in chunks)
    assert chunks[0].text[-WINDOW_OVERLAP:] == chunks[1].text[:WINDOW_OVERLAP]
    assert MAX_CHUNK_CHARS > WINDOW_CHARS


def test_no_structure_falls_back_to_windows():
    text = "sin estructura " * 200
    chunks = chunk_document("ncg_1_2026", pages_of(text))
    assert labels(chunks)[:2] == ["Fragmento 1", "Fragmento 2"]
    assert all(len(chunk.text) <= WINDOW_CHARS for chunk in chunks)


def test_short_unstructured_text_is_one_fragment():
    assert labels(chunk_document("ncg_1_2026", pages_of("Texto breve sin estructura."))) == ["Fragmento 1"]


def test_page_start_tracks_page():
    chunks = chunk_document("ncg_1_2026", pages_of("Artículo 1. Uno.", "continúa el uno.", "Artículo 2. Dos."))
    by_label = {chunk.section_label: chunk for chunk in chunks}
    assert by_label["Artículo 1"].page_start == 1
    assert by_label["Artículo 2"].page_start == 3


def test_empty_pages_no_chunks():
    assert chunk_document("x", []) == []
    assert chunk_document("x", pages_of("", "   \n ")) == []
