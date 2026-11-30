from pathlib import Path

import pytest

from radar_cmf.config import TESSDATA_DIR
from radar_cmf.models import PageText
from radar_cmf.parse import ocr
from radar_cmf.parse.ocr import load_pages, ocr_pages


def fake_ocr(pdf_path: Path, norma_id: str) -> list[PageText]:
    return [PageText(norma_id=norma_id, page_number=1, text="texto reconocido " * 20)]


def must_not_run(pdf_path: Path, norma_id: str) -> list[PageText]:
    raise AssertionError("OCR must not run when the PDF has a text layer")


def test_load_pages_uses_text_layer_without_ocr(text_pdf: Path):
    pages, ocr_used = load_pages(text_pdf, "ncg_999_2026", ocr_fn=must_not_run)
    assert len(pages) == 3
    assert ocr_used is False


def test_load_pages_falls_back_to_ocr(blank_pdf: Path):
    pages, ocr_used = load_pages(blank_pdf, "ncg_998_2026", ocr_fn=fake_ocr)
    assert ocr_used is True
    assert pages[0].text.startswith("texto reconocido")


def test_load_pages_corrupt_pdf_skips_ocr(tmp_path: Path):
    path = tmp_path / "corrupt.pdf"
    path.write_bytes(b"garbage")
    assert load_pages(path, "ncg_997_2026", ocr_fn=must_not_run) == ([], False)


def test_ocr_pages_caches_results(blank_pdf: Path, tmp_path: Path, monkeypatch):
    calls = []
    monkeypatch.setattr(ocr, "_ocr_image", lambda image: calls.append(1) or "pagina reconocida")
    cache_dir = tmp_path / "cache"
    first = ocr_pages(blank_pdf, "ncg_996_2026", cache_dir=cache_dir)
    second = ocr_pages(blank_pdf, "ncg_996_2026", cache_dir=cache_dir)
    assert len(calls) == 2
    assert first == second
    assert [p.page_number for p in first] == [1, 2]


@pytest.mark.skipif(not (TESSDATA_DIR / "spa.traineddata").exists(), reason="falta data/tessdata/spa.traineddata")
def test_ocr_pages_real_tesseract(scanned_pdf: Path, tmp_path: Path):
    [page] = ocr_pages(scanned_pdf, "ncg_995_2026", cache_dir=tmp_path / "cache")
    assert "ARTICULO" in page.text.upper()
