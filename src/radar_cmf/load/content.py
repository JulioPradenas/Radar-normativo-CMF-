from pathlib import Path

from radar_cmf.config import CONTENT_FROM_YEAR
from radar_cmf.ingest.leychile import parse_ley_xml
from radar_cmf.models import Chunk, NormaRecord, PageText
from radar_cmf.parse.chunker import chunk_document
from radar_cmf.parse.ocr import OcrFn, load_pages


def no_ocr(pdf_path: Path, norma_id: str) -> list[PageText]:
    return []


def build_corpus(
    records: list[NormaRecord],
    pdf_dir: Path,
    ley_xmls: dict[str, str] | None = None,
    ocr_fn: OcrFn = no_ocr,
) -> tuple[list[Chunk], dict[str, bool]]:
    """Chunks for the content scope (norma year >= CONTENT_FROM_YEAR plus base laws) and `needs_ocr` flags.

    `needs_ocr` means a downloaded in-scope PDF yielded no usable text even after `ocr_fn`; OCR is off by default.
    """
    chunks: list[Chunk] = []
    ocr_flags: dict[str, bool] = {}
    for record in records:
        pdf_path = pdf_dir / f"{record.norma_id}.pdf"
        if record.fecha.year < CONTENT_FROM_YEAR or not pdf_path.exists():
            continue
        pages, _ = load_pages(pdf_path, record.norma_id, ocr_fn)
        record_chunks = chunk_document(record.norma_id, pages)
        ocr_flags[record.norma_id] = not record_chunks
        chunks += record_chunks
    for norma_id, xml in (ley_xmls or {}).items():
        chunks += parse_ley_xml(xml, norma_id)
    return chunks, {record.norma_id: ocr_flags.get(record.norma_id, False) for record in records}
