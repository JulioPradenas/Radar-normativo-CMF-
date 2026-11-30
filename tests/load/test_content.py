import shutil
from pathlib import Path

import pytest

from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.load.content import build_corpus
from radar_cmf.models import PageText

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def records():
    return parse_listing((FIXTURES / "cmf_ncg_listing_2026-11-27.html").read_text(encoding="utf-8"))


def put_pdf(source: Path, pdf_dir: Path, norma_id: str) -> None:
    pdf_dir.mkdir(exist_ok=True)
    shutil.copy(source, pdf_dir / f"{norma_id}.pdf")


def test_text_pdf_is_chunked_and_not_flagged(records, text_pdf, tmp_path):
    norma_id = records[0].norma_id
    put_pdf(text_pdf, tmp_path / "pdfs", norma_id)
    chunks, flags = build_corpus(records, tmp_path / "pdfs")
    assert [chunk.section_label for chunk in chunks if chunk.norma_id == norma_id] == ["Artículo 1", "Artículo 2", "Artículo 3"]
    assert flags[norma_id] is False


def test_pdf_without_usable_text_is_flagged_and_has_no_chunks(records, blank_pdf, tmp_path):
    norma_id = records[1].norma_id
    put_pdf(blank_pdf, tmp_path / "pdfs", norma_id)
    chunks, flags = build_corpus(records, tmp_path / "pdfs")
    assert flags[norma_id] is True
    assert norma_id not in {chunk.norma_id for chunk in chunks}


def test_ocr_fn_rescues_a_scanned_norma(records, blank_pdf, tmp_path):
    norma_id = records[1].norma_id
    put_pdf(blank_pdf, tmp_path / "pdfs", norma_id)
    ocr_text = "Artículo 1. " + "texto reconocido por ocr " * 20
    chunks, flags = build_corpus(
        records, tmp_path / "pdfs", ocr_fn=lambda path, norma: [PageText(norma_id=norma, page_number=1, text=ocr_text)]
    )
    assert flags[norma_id] is False
    assert any(chunk.norma_id == norma_id for chunk in chunks)


def test_norma_before_content_year_is_not_chunked(records, text_pdf, tmp_path):
    old = next(record for record in records if record.fecha.year < 2020 and record.pdf_url)
    put_pdf(text_pdf, tmp_path / "pdfs", old.norma_id)
    chunks, flags = build_corpus(records, tmp_path / "pdfs")
    assert old.norma_id not in {chunk.norma_id for chunk in chunks}
    assert flags[old.norma_id] is False


def test_missing_pdf_is_not_flagged(records, tmp_path):
    chunks, flags = build_corpus(records, tmp_path / "pdfs")
    assert chunks == []
    assert not any(flags.values())


def test_ley_xml_adds_chunks(records, tmp_path):
    xml = (FIXTURES / "leychile_21521.xml").read_text(encoding="utf-8")
    chunks, _ = build_corpus(records, tmp_path / "pdfs", ley_xmls={"ley_21521": xml})
    assert {chunk.norma_id for chunk in chunks} == {"ley_21521"}
    assert chunks[0].section_label == "Artículo 1"
