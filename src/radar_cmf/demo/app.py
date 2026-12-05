"""App web del demo: una sola página (Preguntar / Radar / Calidad) sobre FastAPI. Un servicio Docker, apto para Render free.

Uso local:  uv run uvicorn radar_cmf.demo.app:app --reload
"""

import json
import os
import threading
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from radar_cmf.demo.engine import CHAT_MODEL, Engine, gemini_clients
from radar_cmf.demo.evaluation import evaluate
from radar_cmf.demo.knowledge_base import ROLES, Document, KnowledgeBase, chunk_body, text_hash

STATIC = Path(__file__).parent / "static"
CACHE_FILE = Path(os.environ.get("EMBEDDINGS_CACHE", Path(__file__).parent / "embeddings_cache.json"))

# Métricas del radar sobre el corpus CMF real (reports/eval_report.md del repo, 27 preguntas).
METRICAS_RADAR = [
    {"metrica": "recall@1 sección: BM25 / vector / híbrido", "valor": "0,77 / 0,85 / 1,00"},
    {"metrica": "recall@3 sección (los tres modos)", "valor": "1,00"},
    {"metrica": "Accuracy del router / exact match de citas", "valor": "1,00 / 1,00"},
    {"metrica": "Juez LLM: faithfulness / answer relevancy", "valor": "1,00 / 0,97"},
    {"metrica": "Relaciones modifica (F1, LLM vs tabla CMF)", "valor": "0,65"},
]

embed_fn, llm = gemini_clients()
kb = KnowledgeBase(embed_fn=embed_fn)
engine = Engine(kb, llm)
state: dict = {"eval": None}


def _load_cache() -> None:
    if CACHE_FILE.exists():
        kb.vectors.update({k: np.asarray(v, dtype=np.float32) for k, v in json.loads(CACHE_FILE.read_text()).items()})


def _save_cache() -> None:
    if not kb.vectors:
        return
    try:
        CACHE_FILE.write_text(json.dumps({k: [round(float(x), 6) for x in v] for k, v in kb.vectors.items()}))
    except OSError:
        pass


def _warm_up() -> None:
    _load_cache()
    kb.ensure_embeddings()
    _save_cache()
    state["eval"] = evaluate(engine)


@asynccontextmanager
async def lifespan(_: FastAPI):
    state["eval"] = evaluate(engine)  # BM25 al instante; con embeddings se recalcula en segundo plano
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(title="Radar CMF · demo base de conocimiento", lifespan=lifespan)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "documentos": len(kb.docs), "embeddings": kb.embedding_status}


class PreguntaIn(BaseModel):
    pregunta: str = Field(min_length=3, max_length=500)
    rol: str


@app.post("/api/preguntar")
def preguntar(body: PreguntaIn) -> dict:
    if body.rol not in ROLES:
        raise HTTPException(400, "rol desconocido")
    return engine.ask(body.pregunta.strip(), body.rol)


@app.get("/api/estado")
def estado() -> dict:
    return {
        "roles": ROLES,
        "documentos": len(kb.docs),
        "secciones": len(kb.chunks),
        "actualizado": kb.actualizado.isoformat(),
        "busqueda": "híbrida (BM25 + vectores, RRF)" if kb.vector_ready else "BM25",
        "embeddings": kb.embedding_status,
        "llm": CHAT_MODEL if llm else "sin clave: respuestas extractivas",
    }


@app.get("/api/documentos")
def documentos(rol: str) -> list[dict]:
    if rol not in ROLES:
        raise HTTPException(400, "rol desconocido")
    stale = kb.desactualizados()
    return [
        {
            "doc_id": d.doc_id,
            "titulo": d.titulo,
            "tipo": d.tipo,
            "area": d.area,
            "fecha": d.fecha.isoformat(),
            "vigente": d.vigente,
            "visible": d.visible_para(rol),
            "roles": sorted(d.roles),
            "origen": d.origen,
            "revisar": d.doc_id in stale,
        }
        for d in sorted(kb.docs.values(), key=lambda d: (d.es_norma, d.doc_id))
    ]


class DocumentoIn(BaseModel):
    titulo: str = Field(min_length=3, max_length=160)
    texto: str = Field(min_length=20, max_length=20_000)
    roles: list[str] = Field(min_length=1)
    tipo: str = "Documento"


@app.post("/api/documentos")
def subir_documento(body: DocumentoIn) -> dict:
    roles = {r for r in body.roles if r in ROLES or r == "todos"}
    if not roles:
        raise HTTPException(400, "roles inválidos")
    doc_id = f"doc_{text_hash(body.titulo + body.texto)[:8]}"
    doc = Document(
        doc_id=doc_id, titulo=body.titulo.strip(), tipo=body.tipo, fecha=date.today(), roles=roles, area="Subido en vivo", origen="subido"
    )
    doc.chunks = chunk_body(doc_id, body.texto, doc.titulo)
    kb.add_document(doc)
    state["eval"] = evaluate(engine)
    return {"doc_id": doc_id, "secciones": len(doc.chunks), "busqueda": "híbrida" if kb.vector_ready else "BM25"}


@app.get("/api/radar")
def radar() -> dict:
    normas = [d for d in kb.docs.values() if d.es_norma]
    edges = [{"desde": d.doc_id, "hacia": t, "tipo": "modifica"} for d in normas for t in d.modifica]
    edges += [{"desde": d.doc_id, "hacia": t, "tipo": "deroga"} for d in normas for t in d.deroga]
    citan = {d.doc_id: [x.doc_id for x in kb.docs.values() if not x.es_norma and d.doc_id in x.normas] for d in normas}
    return {
        "normas": [
            {
                "doc_id": d.doc_id,
                "titulo": d.titulo,
                "fecha": d.fecha.isoformat(),
                "vigente": d.vigente,
                "documentos_internos": citan[d.doc_id],
            }
            for d in sorted(normas, key=lambda d: d.fecha)
        ],
        "relaciones": edges,
        "por_publicar": [{"doc_id": d.doc_id, "titulo": d.titulo, "fecha": d.fecha.isoformat()} for d in kb.staged.values()],
        "alertas": [
            {
                "fecha": a.fecha.isoformat(),
                "norma_id": a.norma_id,
                "titulo": a.titulo,
                "resumen": a.resumen,
                "modifica": a.modifica,
                "deroga": a.deroga,
                "impactados": a.impactados,
            }
            for a in kb.alertas
        ],
    }


@app.post("/api/radar/publicar/{norma_id}")
def publicar(norma_id: str) -> dict:
    try:
        alerta = kb.publicar(norma_id)
    except KeyError as error:
        raise HTTPException(404, "norma no encontrada o ya publicada") from error
    state["eval"] = evaluate(engine)
    return {"norma_id": alerta.norma_id, "impactados": alerta.impactados}


@app.get("/api/calidad")
def calidad() -> dict:
    return {
        "demo": state["eval"],
        "radar": METRICAS_RADAR,
        "consultas": [
            {
                "fecha": c.fecha.isoformat(),
                "rol": ROLES[c.rol],
                "pregunta": c.pregunta,
                "ruta": c.ruta,
                "modo": c.modo,
                "citas": c.citas,
                "bloqueados": c.bloqueados,
                "segundos": c.segundos,
            }
            for c in kb.consultas[:50]
        ],
        "ultimo_error_llm": engine.last_llm_error,
    }


@app.post("/api/reiniciar")
def reiniciar() -> dict:
    kb.reset()
    threading.Thread(target=_warm_up, daemon=True).start()
    return {"ok": True}
