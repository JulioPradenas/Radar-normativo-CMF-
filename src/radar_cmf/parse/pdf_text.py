from pathlib import Path

from pypdf import PdfReader

from radar_cmf.models import PageText

MIN_PAGE_CHARS = 200
MIN_TEXT_RATIO = 0.5


def extract_pages(pdf_path: Path, norma_id: str) -> list[PageText]:
    """Extract text per page. A missing or corrupt PDF yields [] so one bad norma cannot stop a daily run."""
    try:
        reader = PdfReader(pdf_path)
        raw_pages = list(reader.pages)
    except Exception:
        return []
    pages = []
    for number, page in enumerate(raw_pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append(PageText(norma_id=norma_id, page_number=number, text=text))
    return pages


def text_layer_ratio(pages: list[PageText], min_chars: int = MIN_PAGE_CHARS) -> float:
    if not pages:
        return 0.0
    return sum(len(page.text.strip()) >= min_chars for page in pages) / len(pages)


def needs_ocr(pages: list[PageText]) -> bool:
    return text_layer_ratio(pages) < MIN_TEXT_RATIO
