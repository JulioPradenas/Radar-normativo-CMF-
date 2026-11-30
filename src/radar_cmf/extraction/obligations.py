from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel

from radar_cmf.llm.client import LlmClient
from radar_cmf.models import Chunk, Obligacion

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "extraer_obligaciones.md"


class ExtractedObligaciones(BaseModel):
    obligaciones: list[Obligacion]


def build_obligations_input(chunks: list[Chunk], max_chars: int = 12000) -> str:
    text = "\n\n".join(f"[section_label={chunk.section_label}]\n{chunk.text}" for chunk in chunks)
    return text[:max_chars]


def extract_obligations(chunks: list[Chunk], llm: LlmClient) -> list[Obligacion]:
    """One LLM call per norma_id; stamps norma_id on each extracted item."""
    by_norma: dict[str, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        by_norma[chunk.norma_id].append(chunk)
    extracted: list[Obligacion] = []
    for norma_id, group in by_norma.items():
        prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{texto}", build_obligations_input(group))
        batch = llm.generate_json(prompt, ExtractedObligaciones)
        extracted.extend(item.model_copy(update={"norma_id": norma_id}) for item in batch.obligaciones)
    return extracted
