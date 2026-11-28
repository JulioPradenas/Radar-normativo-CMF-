from datetime import date
from enum import StrEnum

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
