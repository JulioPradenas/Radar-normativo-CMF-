from pathlib import Path

from pydantic import BaseModel

from radar_cmf.llm.client import LlmClient
from radar_cmf.models import NormaRef, PageText

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "extraer_relaciones.md"


class ExtractedRelations(BaseModel):
    modifica: list[NormaRef]
    deroga: list[NormaRef]


def build_relations_input(pages: list[PageText], max_chars: int = 12000) -> str:
    """First 3 and last 2 pages (where a norma states what it modifies or repeals); all of them if the PDF has 5 or fewer."""
    selected = pages if len(pages) <= 5 else pages[:3] + pages[-2:]
    text = "\n\n".join(f"--- página {page.page_number} ---\n{page.text}" for page in selected)
    return text[:max_chars]


def extract_relations(norma_id: str, pages: list[PageText], llm: LlmClient) -> ExtractedRelations:
    prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{texto}", build_relations_input(pages))
    return llm.generate_json(prompt, ExtractedRelations)
