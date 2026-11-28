from pathlib import Path

from radar_cmf.models import PageText
from radar_cmf.parse.pdf_text import extract_pages, needs_ocr, text_layer_ratio


def test_extract_pages_text_pdf(text_pdf: Path):
    pages = extract_pages(text_pdf, "ncg_999_2026")
    assert len(pages) == 3
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert all(p.norma_id == "ncg_999_2026" for p in pages)
    assert "Artículo 1" in pages[0].text
    assert "Artículo 2" in pages[1].text
    assert needs_ocr(pages) is False


def test_blank_pdf_needs_ocr(blank_pdf: Path):
    pages = extract_pages(blank_pdf, "ncg_998_2026")
    assert len(pages) == 2
    assert text_layer_ratio(pages) == 0.0
    assert needs_ocr(pages) is True


def test_corrupt_pdf_returns_empty(tmp_path: Path):
    path = tmp_path / "corrupt.pdf"
    path.write_bytes(b"this is not a pdf at all \x00\x01\x02")
    assert extract_pages(path, "ncg_997_2026") == []


def test_missing_file_returns_empty(tmp_path: Path):
    assert extract_pages(tmp_path / "nope.pdf", "ncg_996_2026") == []


def test_ratio_counts_pages_above_threshold():
    pages = [PageText(norma_id="x", page_number=i, text=text) for i, text in enumerate(["a" * 300, "b" * 10, "c" * 250, ""], start=1)]
    assert text_layer_ratio(pages) == 0.5
    assert text_layer_ratio(pages, min_chars=5) == 0.75


def test_no_pages_needs_ocr():
    assert text_layer_ratio([]) == 0.0
    assert needs_ocr([]) is True
