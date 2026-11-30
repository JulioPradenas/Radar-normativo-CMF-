from collections.abc import Callable
from datetime import date

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field, field_validator

from radar_cmf.agent.citations import DISCLAIMER, Answer
from radar_cmf.models import NormaRecord

AskFn = Callable[[str], Answer]
NovedadesFn = Callable[..., tuple[date, list[NormaRecord]]]


class PreguntaIn(BaseModel):
    pregunta: str = Field(min_length=1)

    @field_validator("pregunta")
    @classmethod
    def strip_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("pregunta vacía")
        return stripped


class CitaOut(BaseModel):
    norma_id: str
    section_label: str


class RespuestaOut(BaseModel):
    texto: str
    citas: list[CitaOut]
    disclaimer: str = DISCLAIMER


class NovedadOut(BaseModel):
    norma_id: str
    numero: int
    fecha: date
    titulo: str
    vigente_fuente: bool
    pdf_url: str | None


class NovedadesOut(BaseModel):
    snapshot_date: date
    items: list[NovedadOut]


def create_app(ask: AskFn, list_novedades: NovedadesFn) -> FastAPI:
    app = FastAPI(title="Radar normativo CMF", version="0.1.0")

    @app.get("/salud")
    def salud() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/preguntar", response_model=RespuestaOut)
    def preguntar(body: PreguntaIn) -> RespuestaOut:
        answer = ask(body.pregunta)
        return RespuestaOut(texto=answer.text, citas=[CitaOut(**c.model_dump()) for c in answer.citations])

    @app.get("/novedades", response_model=NovedadesOut)
    def novedades(desde: int = Query(default=2026, ge=1981), limit: int = Query(default=20, ge=1, le=100)) -> NovedadesOut:
        snapshot_date, records = list_novedades(desde=desde, limit=limit)
        return NovedadesOut(
            snapshot_date=snapshot_date,
            items=[
                NovedadOut(
                    norma_id=record.norma_id,
                    numero=record.numero,
                    fecha=record.fecha,
                    titulo=record.titulo,
                    vigente_fuente=record.vigente_fuente,
                    pdf_url=record.pdf_url,
                )
                for record in records
            ],
        )

    return app
