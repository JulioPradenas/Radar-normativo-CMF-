from pydantic import BaseModel

from radar_cmf.agent.graph_repo import GraphFact
from radar_cmf.models import ScoredChunk

DISCLAIMER = "Esta respuesta no constituye asesoría legal."
NO_EVIDENCE_MESSAGE = "No encontré respaldo en la normativa indexada para responder esta pregunta."
GRAPH_SECTION_LABEL = "Tabla de normativa CMF"


class Citation(BaseModel):
    norma_id: str
    section_label: str


class Answer(BaseModel):
    text: str
    citations: list[Citation]


def _key(norma_id: str, section_label: str) -> tuple[str, str]:
    return norma_id.strip().casefold(), section_label.strip().casefold()


def validate_citations(answer: Answer, contexts: list[ScoredChunk], facts: list[GraphFact]) -> Answer:
    """Keeps citations that point at a retrieved chunk or graph fact; with none left, returns the no-evidence message."""
    allowed = {_key(c.norma_id, c.section_label) for c in contexts}
    allowed |= {_key(f.norma_id, GRAPH_SECTION_LABEL) for f in facts if f.in_corpus}
    valid = [c for c in answer.citations if _key(c.norma_id, c.section_label) in allowed]
    if not valid:
        return Answer(text=NO_EVIDENCE_MESSAGE, citations=[])
    return Answer(text=answer.text, citations=valid)


def with_disclaimer(text: str) -> str:
    return text if text.endswith(DISCLAIMER) else f"{text}\n\n{DISCLAIMER}"
