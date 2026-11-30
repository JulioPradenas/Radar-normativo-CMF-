import re
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel

from radar_cmf.consolidado.join import ConsolidatedArticle, consolidate_articles
from radar_cmf.llm.client import LlmClient
from radar_cmf.models import Chunk, Obligacion

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "extraer_obligaciones.md"
DUTY_RE = re.compile(r"deber[áa]|deben |obligad", re.I)
PLAZO_RE = re.compile(r"plazo|meses|d[íi]as", re.I)
TRANSITORIO_RE = re.compile(r"artículo (primero|segundo|tercero|cuarto|quinto|sexto|séptimo|octavo|noveno|único)", re.I)
MAX_ARTICLE_CHARS = 8000
MAX_INPUT_CHARS = 50000


class ExtractedObligaciones(BaseModel):
    obligaciones: list[Obligacion]


def _keep(article: ConsolidatedArticle) -> bool:
    if len(article.text) > MAX_ARTICLE_CHARS:
        return False
    return bool(DUTY_RE.search(article.text) or PLAZO_RE.search(article.text))


def _block(article: ConsolidatedArticle) -> str:
    return f"[section_label={article.section_label}]\n{article.text}"


def _pack(articles: list[ConsolidatedArticle], max_chars: int, prefix: list[str] | None = None) -> list[str]:
    blocks = list(prefix or [])
    used = len("\n\n".join(blocks))
    for article in articles:
        block = _block(article)
        extra = len(block) + (2 if blocks else 0)
        if used + extra > max_chars:
            if not blocks:
                return [block[:max_chars]]
            continue
        blocks.append(block)
        used += extra
    return blocks


def build_obligations_input(chunks: list[Chunk], max_chars: int = MAX_INPUT_CHARS) -> str:
    articles = [article for article in consolidate_articles(chunks) if _keep(article)]
    transitorios = [article for article in articles if TRANSITORIO_RE.search(article.section_label)]
    main = [article for article in articles if article not in transitorios]
    reserved = sum(len(_block(article)) + 2 for article in transitorios)
    main_budget = max(max_chars - reserved, min(max_chars, 12_000))
    blocks = _pack(main, main_budget)
    if transitorios:
        blocks = _pack(transitorios, max_chars, prefix=blocks)
    return "\n\n".join(blocks)


def extract_obligations(chunks: list[Chunk], llm: LlmClient) -> list[Obligacion]:
    """One LLM call per norma_id; stamps norma_id on each extracted item."""
    by_norma: dict[str, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        by_norma[chunk.norma_id].append(chunk)
    extracted: list[Obligacion] = []
    for norma_id, group in by_norma.items():
        prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{texto}", build_obligations_input(group, max_chars=MAX_INPUT_CHARS))
        batch = llm.generate_json(prompt, ExtractedObligaciones)
        extracted.extend(item.model_copy(update={"norma_id": norma_id}) for item in batch.obligaciones)
    return extracted
