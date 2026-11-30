from collections.abc import Callable
from datetime import date

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from radar_cmf.agent.citations import DISCLAIMER, Answer
from radar_cmf.alerts.digest import AlertDigest, format_alert_markdown
from radar_cmf.cadencia.panel import CadenceReport, format_cadencia_markdown
from radar_cmf.consolidado.join import ConsolidatedArticle, format_consolidado_markdown
from radar_cmf.models import NormaRecord

AskFn = Callable[[str], Answer]
NovedadesFn = Callable[..., tuple[date, list[NormaRecord]]]
AlertasFn = Callable[[], AlertDigest]
CadenciaFn = Callable[[], CadenceReport]
ConsolidadoFn = Callable[..., list[ConsolidatedArticle]]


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


class AlertaItemOut(BaseModel):
    norma_id: str
    numero: int
    fecha: date
    titulo: str


class RelacionNuevaOut(BaseModel):
    source_id: str
    target_id: str
    relation_type: str


class AlertasOut(BaseModel):
    from_date: date
    to_date: date
    nuevas: list[AlertaItemOut]
    dejaron_de_vigir: list[AlertaItemOut]
    relaciones_nuevas: list[RelacionNuevaOut]
    markdown: str


def _alerta_item(record: NormaRecord) -> AlertaItemOut:
    return AlertaItemOut(norma_id=record.norma_id, numero=record.numero, fecha=record.fecha, titulo=record.titulo)


class CadenciaOut(BaseModel):
    snapshot_date: date
    total: int
    by_year: dict[int, int]
    peak_year: int | None
    peak_month: int | None
    peak_count: int | None
    window_mean: float | None
    markdown: str


class ArticuloConsolidadoOut(BaseModel):
    norma_id: str
    section_label: str
    n_parts: int
    text: str


class ConsolidadoOut(BaseModel):
    items: list[ArticuloConsolidadoOut]
    markdown: str


def create_app(
    ask: AskFn,
    list_novedades: NovedadesFn,
    alertas: AlertasFn | None = None,
    cadencia: CadenciaFn | None = None,
    consolidado: ConsolidadoFn | None = None,
) -> FastAPI:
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

    @app.get("/alertas", response_model=AlertasOut)
    def get_alertas() -> AlertasOut:
        if alertas is None:
            empty = AlertDigest(from_date=date.min, to_date=date.min, nuevas=[], dejaron_de_vigir=[], relaciones_nuevas=[])
            digest = empty
        else:
            digest = alertas()
        return AlertasOut(
            from_date=digest.from_date,
            to_date=digest.to_date,
            nuevas=[_alerta_item(record) for record in digest.nuevas],
            dejaron_de_vigir=[_alerta_item(record) for record in digest.dejaron_de_vigir],
            relaciones_nuevas=[
                RelacionNuevaOut(
                    source_id=relation.source_id,
                    target_id=relation.target_id,
                    relation_type=relation.relation_type.value,
                )
                for relation in digest.relaciones_nuevas
            ],
            markdown=format_alert_markdown(digest) if alertas is not None else "",
        )

    @app.get("/cadencia", response_model=CadenciaOut)
    def get_cadencia() -> CadenciaOut:
        if cadencia is None:
            report = CadenceReport(
                snapshot_date=date.min,
                total=0,
                by_year={},
                peak=None,
                window_start=2019,
                window_mean=None,
            )
        else:
            report = cadencia()
        peak = report.peak
        return CadenciaOut(
            snapshot_date=report.snapshot_date,
            total=report.total,
            by_year=report.by_year,
            peak_year=None if peak is None else peak.year,
            peak_month=None if peak is None else peak.month,
            peak_count=None if peak is None else peak.count,
            window_mean=report.window_mean,
            markdown=format_cadencia_markdown(report) if cadencia is not None else "",
        )

    @app.get("/consolidado", response_model=ConsolidadoOut)
    def get_consolidado(
        norma_id: str = Query(min_length=1),
        articulo: str | None = Query(default=None),
    ) -> ConsolidadoOut:
        if consolidado is None:
            items: list[ConsolidatedArticle] = []
        else:
            items = consolidado(norma_id=norma_id, articulo=articulo)
        if not items:
            raise HTTPException(status_code=404, detail="No hay texto consolidado para esa norma o artículo.")
        return ConsolidadoOut(
            items=[
                ArticuloConsolidadoOut(
                    norma_id=item.norma_id,
                    section_label=item.section_label,
                    n_parts=item.n_parts,
                    text=item.text,
                )
                for item in items
            ],
            markdown=format_consolidado_markdown(items),
        )

    return app
