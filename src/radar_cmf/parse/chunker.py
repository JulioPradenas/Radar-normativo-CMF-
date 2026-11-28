import re
from bisect import bisect_right

from radar_cmf.models import Chunk, PageText

MAX_CHUNK_CHARS = 2000
WINDOW_CHARS = 1500
WINDOW_OVERLAP = 200

# A heading must end its line or be followed by punctuation, so "el artículo 5 de la ley" in prose does not split a section.
ARTICLE_RE = re.compile(r"(?im)^\s*art[ií]culo\s+(\d+|[úu]nico|[a-záéíóú]+)\s*[°º]?\s*(transitorio)?\s*(?=[.:\-–]|$)[.:\-–]*")
SECTION_RE = re.compile(r"(?m)^\s*([IVXL]{1,6})\.\s+[A-ZÁÉÍÓÚ]")


def article_label(number: str, transitorio: str | None) -> str:
    label = f"Artículo {number.lower()}"
    return f"{label} transitorio" if transitorio else label


def _windows(text: str) -> list[tuple[int, str]]:
    """(offset, text) windows of WINDOW_CHARS that repeat the last WINDOW_OVERLAP chars of the previous one."""
    windows = []
    start = 0
    while True:
        windows.append((start, text[start : start + WINDOW_CHARS]))
        if start + WINDOW_CHARS >= len(text):
            return windows
        start += WINDOW_CHARS - WINDOW_OVERLAP


def split_section(label: str, text: str) -> list[tuple[str, int, str]]:
    """(label, offset in text, text) pieces; a section over MAX_CHUNK_CHARS becomes overlapping '(parte n)' windows."""
    if len(text) <= MAX_CHUNK_CHARS:
        return [(label, 0, text)]
    return [(f"{label} (parte {n})", offset, piece) for n, (offset, piece) in enumerate(_windows(text), start=1)]


def _segments(full_text: str) -> list[tuple[str, int, int]]:
    """(label, start, end) spans: articles first, then roman sections, else one unstructured span."""
    for pattern, make_label in (
        (ARTICLE_RE, lambda m: article_label(m.group(1), m.group(2))),
        (SECTION_RE, lambda m: f"Sección {m.group(1)}"),
    ):
        matches = list(pattern.finditer(full_text))
        if not matches:
            continue
        starts = [m.start() for m in matches] + [len(full_text)]
        segments = [(make_label(m), starts[i], starts[i + 1]) for i, m in enumerate(matches)]
        if full_text[: starts[0]].strip():
            segments.insert(0, ("Encabezado", 0, starts[0]))
        return segments
    return [("", 0, len(full_text))]


def chunk_document(norma_id: str, pages: list[PageText]) -> list[Chunk]:
    full_text = "\n".join(page.text for page in pages)
    if not full_text.strip():
        return []
    page_starts, offset = [], 0
    for page in pages:
        page_starts.append(offset)
        offset += len(page.text) + 1

    def page_at(position: int) -> int:
        return pages[bisect_right(page_starts, position) - 1].page_number

    pieces: list[tuple[str, int, str]] = []
    for label, start, end in _segments(full_text):
        raw = full_text[start:end]
        text = raw.strip()
        if not text:
            continue
        text_start = start + len(raw) - len(raw.lstrip())
        if label:
            pieces += [(piece_label, text_start + offset, piece) for piece_label, offset, piece in split_section(label, text)]
        else:
            windows = [(0, text)] if len(text) <= MAX_CHUNK_CHARS else _windows(text)
            pieces += [(f"Fragmento {n}", text_start + offset, piece) for n, (offset, piece) in enumerate(windows, start=1)]
    return [
        Chunk(
            chunk_id=f"{norma_id}#{ordinal:03d}",
            norma_id=norma_id,
            section_label=label,
            ordinal=ordinal,
            page_start=page_at(position),
            text=text,
        )
        for ordinal, (label, position, text) in enumerate(pieces, start=1)
    ]
