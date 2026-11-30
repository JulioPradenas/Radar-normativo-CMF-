import re
from collections import defaultdict

from pydantic import BaseModel

from radar_cmf.models import Chunk
from radar_cmf.parse.chunker import WINDOW_OVERLAP

PART_SUFFIX = re.compile(r"\s*\(parte \d+\)$")


class ConsolidatedArticle(BaseModel):
    norma_id: str
    section_label: str
    n_parts: int
    text: str
    ordinal: int = 0


def base_section_label(label: str) -> str:
    return PART_SUFFIX.sub("", label).strip()


def stitch_parts(parts: list[str], overlap: int = WINDOW_OVERLAP) -> str:
    if not parts:
        return ""
    text = parts[0]
    for piece in parts[1:]:
        prefix = text[-overlap:] if overlap and len(text) >= overlap else text
        text += piece[len(prefix) :] if piece.startswith(prefix) else piece
    return text


def consolidate_articles(
    chunks: list[Chunk],
    norma_id: str | None = None,
    articulo: str | None = None,
) -> list[ConsolidatedArticle]:
    grouped: dict[tuple[str, str], list[Chunk]] = defaultdict(list)
    wanted = None if articulo is None else articulo.casefold().strip()
    for chunk in chunks:
        if norma_id is not None and chunk.norma_id != norma_id:
            continue
        label = base_section_label(chunk.section_label)
        if wanted is not None and label.casefold() != wanted:
            continue
        grouped[(chunk.norma_id, label)].append(chunk)
    articles = []
    for (nid, label), parts in grouped.items():
        parts.sort(key=lambda chunk: chunk.ordinal)
        articles.append(
            ConsolidatedArticle(
                norma_id=nid,
                section_label=label,
                n_parts=len(parts),
                text=stitch_parts([part.text for part in parts]),
                ordinal=parts[0].ordinal,
            )
        )
    articles.sort(key=lambda item: (item.norma_id, item.ordinal))
    return articles


def format_consolidado_markdown(articles: list[ConsolidatedArticle]) -> str:
    if not articles:
        return "# Consolidado\n\n(sin artículos)\n"
    blocks = []
    for item in articles:
        blocks.append(
            f"# {item.norma_id} — {item.section_label}\n\n"
            f"{item.n_parts} parte(s) unidas. No es texto vigente artículo a artículo.\n\n"
            f"{item.text}\n"
        )
    return "\n".join(blocks)
