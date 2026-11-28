import json
from collections.abc import Callable
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image

from radar_cmf.config import OCR_CACHE_DIR, OCR_DPI, TESSDATA_DIR
from radar_cmf.models import PageText
from radar_cmf.parse.pdf_text import extract_pages, needs_ocr

OcrFn = Callable[[Path, str], list[PageText]]


def _ocr_image(image: Image.Image) -> str:
    return pytesseract.image_to_string(image, lang="spa", config=f'--tessdata-dir "{TESSDATA_DIR.resolve()}"')


def _to_pages(norma_id: str, texts: list[str]) -> list[PageText]:
    return [PageText(norma_id=norma_id, page_number=number, text=text) for number, text in enumerate(texts, start=1)]


def ocr_pages(pdf_path: Path, norma_id: str, cache_dir: Path = OCR_CACHE_DIR) -> list[PageText]:
    """OCR every page with local Tesseract (free). Results are cached per norma so a PDF is never recognized twice."""
    cache_path = cache_dir / f"{norma_id}.json"
    if cache_path.exists():
        return [
            PageText(norma_id=norma_id, page_number=number, text=text) for number, text in enumerate(json.loads(cache_path.read_text()), 1)
        ]
    document = pdfium.PdfDocument(pdf_path)
    texts = [_ocr_image(page.render(scale=OCR_DPI / 72).to_pil()) for page in document]
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(texts, ensure_ascii=False))
    return _to_pages(norma_id, texts)


def load_pages(pdf_path: Path, norma_id: str, ocr_fn: OcrFn = ocr_pages) -> tuple[list[PageText], bool]:
    """Text layer when present, OCR otherwise. Returns (pages, ocr_used); a corrupt PDF gives ([], False)."""
    pages = extract_pages(pdf_path, norma_id)
    if pages and needs_ocr(pages):
        return ocr_fn(pdf_path, norma_id), True
    return pages, False
