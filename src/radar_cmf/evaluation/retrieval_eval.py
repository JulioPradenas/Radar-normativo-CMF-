import re
from pathlib import Path
from typing import Literal

import pandas as pd
import yaml
from pydantic import BaseModel

from radar_cmf.agent.citations import Answer, Citation
from radar_cmf.models import ScoredChunk
from radar_cmf.retrieval.hybrid import HybridRetriever

PART_SUFFIX = re.compile(r"\s*\(parte \d+\)$")


class GoldenItem(BaseModel):
    id: str
    route: Literal["grafo", "contenido"]
    question: str
    expected_norma_ids: list[str]
    expected_sections: list[Citation]
    reference_answer: str


def load_golden_set(path: Path) -> list[GoldenItem]:
    return [GoldenItem(**item) for item in yaml.safe_load(path.read_text(encoding="utf-8"))]


def _base_label(label: str) -> str:
    return PART_SUFFIX.sub("", label).strip().casefold()


def _section_key(norma_id: str, label: str) -> tuple[str, str]:
    return norma_id, _base_label(label)


def recall_at_k(retrieved: list[ScoredChunk], expected: list[Citation], k: int, level: Literal["norma", "seccion"]) -> float:
    """Share of expected norms (or sections) present in the top-k chunks; '(parte n)' splits count as their section."""
    if not expected:
        return 0.0
    top = retrieved[:k]
    if level == "norma":
        found = {c.norma_id for c in top}
        wanted = {e.norma_id for e in expected}
    else:
        found = {_section_key(c.norma_id, c.section_label) for c in top}
        wanted = {_section_key(e.norma_id, e.section_label) for e in expected}
    return len(wanted & found) / len(wanted)


def citation_exact_match(answer: Answer, expected: list[Citation]) -> bool:
    wanted = {_section_key(e.norma_id, e.section_label) for e in expected}
    return any(_section_key(c.norma_id, c.section_label) in wanted for c in answer.citations)


def run_retrieval_eval(items: list[GoldenItem], retrievers: dict[str, HybridRetriever], ks: tuple[int, ...] = (1, 3, 5, 8)) -> pd.DataFrame:
    """One row per (mode, level, k) with the mean recall over the content questions."""
    content = [i for i in items if i.route == "contenido"]
    rows = []
    for mode, retriever in retrievers.items():
        results = {item.id: retriever.search(item.question, max(ks)) for item in content}
        for level in ("norma", "seccion"):
            for k in ks:
                scores = [recall_at_k(results[i.id], i.expected_sections, k, level) for i in content]
                rows.append({"mode": mode, "level": level, "k": k, "recall": sum(scores) / len(scores), "n": len(scores)})
    return pd.DataFrame(rows)
