from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class RelationType(StrEnum):
    MODIFICA = "modifica"
    MODIFICADA_POR = "modificada_por"
    DEROGA = "deroga"
    DEROGADA_POR = "derogada_por"


class Relation(BaseModel):
    source_id: str
    target_id: str
    relation_type: RelationType
    target_fecha: date | None


class NormaRecord(BaseModel):
    norma_id: str
    tipo: str
    numero: int
    fecha: date
    titulo: str
    pdf_url: str | None
    vigente_fuente: bool
    relations: list[Relation]


class PageText(BaseModel):
    norma_id: str
    page_number: int
    text: str


class NormaRef(BaseModel):
    tipo: Literal["NCG", "CIR", "OFC", "OFO", "LEY", "DL"]
    numero: int

    @property
    def key(self) -> str:
        return f"{self.tipo}-{self.numero}"


class Chunk(BaseModel):
    chunk_id: str
    norma_id: str
    section_label: str
    ordinal: int
    page_start: int
    text: str


class Obligacion(BaseModel):
    norma_id: str
    section_label: str
    sujeto: str
    deber: str
    plazo: str | None = None


class ScoredChunk(BaseModel):
    chunk_id: str
    norma_id: str
    section_label: str
    text: str
    score: float
