"""Responde preguntas con el agente del radar, filtrando por rol antes de buscar.

Gemini responde con citas validadas; si no hay clave o la API falla, un respaldo extractivo cita la mejor evidencia.
"""

import os
import re
import time
from datetime import datetime
from typing import TypeVar

import numpy as np
from pydantic import BaseModel

from radar_cmf.agent.citations import DISCLAIMER, Answer, Citation
from radar_cmf.agent.graph import build_agent
from radar_cmf.demo.knowledge_base import SANTIAGO, Consulta, KnowledgeBase
from radar_cmf.models import ScoredChunk
from radar_cmf.retrieval.hybrid import HybridRetriever

T = TypeVar("T", bound=BaseModel)
EVIDENCE = re.compile(r"\[norma_id=(?P<doc>[^|\]]+?) \| section_label=(?P<label>[^\]]+?)\]\n(?P<text>.*?)(?=\n\n\[norma_id=|\Z)", re.DOTALL)
EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
CHAT_MODEL = os.environ.get("CHAT_MODEL", "gemini-3.5-flash-lite")


class ExtractiveLlm:
    """Respaldo sin LLM: arma la respuesta con las dos mejores evidencias y las cita tal cual."""

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        blocks = list(EVIDENCE.finditer(prompt))[:2]
        sentences = []
        for block in blocks:
            content = block["text"].split("\n", 1)[-1].strip()  # la primera línea es «título · sección»
            first = re.split(r"(?<=[.;])\s+(?=[A-ZÁÉÍÓÚÑ])", content, maxsplit=2)
            sentences.append(" ".join(first[:2]))
        answer = Answer(
            text=" ".join(sentences),
            citations=[Citation(norma_id=b["doc"].strip(), section_label=b["label"].strip()) for b in blocks],
        )
        return schema.model_validate(answer.model_dump())


def gemini_clients():
    """(embed_fn, llm) con la API de Gemini, o (None, None) si no hay GEMINI_API_KEY."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, None
    from google import genai
    from google.genai import types

    from radar_cmf.llm.client import GeminiClient

    client = genai.Client(api_key=key)

    def embed(texts: list[str], task_type: str) -> list[list[float]]:
        response = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=texts,
            config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBEDDING_DIM),
        )
        return [embedding.values for embedding in response.embeddings]

    llm = GeminiClient(model=CHAT_MODEL, min_interval_seconds=float(os.environ.get("GEMINI_MIN_INTERVAL_SECONDS", "2")))
    return embed, llm


class _Bm25Only:
    def __init__(self, index) -> None:
        self.index = index

    def search(self, query: str, k: int) -> list[ScoredChunk]:
        return self.index.search(query, k)


class Engine:
    def __init__(self, kb: KnowledgeBase, llm=None) -> None:
        self.kb = kb
        self.llm = llm
        self.fallback = ExtractiveLlm()
        self.last_llm_error = ""

    def retriever(self, rol: str | None, mode: str = "auto") -> tuple[HybridRetriever, str]:
        if mode == "auto":
            mode = "hybrid" if self.kb.vector_ready else "bm25"
        if mode in ("vector", "hybrid") and not self.kb.vector_ready:
            mode = "bm25"
        cache: dict[str, np.ndarray] = {}

        def vector_fn(query: str, k: int) -> list[ScoredChunk]:
            if query not in cache:
                cache[query] = np.asarray(self.kb.embed_fn([query], "RETRIEVAL_QUERY")[0], dtype=np.float32)
            return self.kb.vector_search(cache[query], rol, k)

        return HybridRetriever(_Bm25Only(self.kb.bm25(rol)), vector_fn, mode=mode), mode

    def ask(self, question: str, rol: str) -> dict:
        start = time.perf_counter()
        retriever, mode = self.retriever(rol)
        llm_mode = "gemini" if self.llm else "extractivo"
        try:
            state = build_agent(retriever, self.llm or self.fallback, self.kb.graph).invoke({"question": question})
        except Exception as error:  # cuota agotada, red, etc.: el demo responde igual
            self.last_llm_error = f"{type(error).__name__}: {str(error)[:160]}"
            if mode != "bm25":
                retriever, mode = self.retriever(rol, "bm25")
            state = build_agent(retriever, self.fallback, self.kb.graph).invoke({"question": question})
            llm_mode = "extractivo (respaldo)"
        answer: Answer = state["answer"]
        contexts: list[ScoredChunk] = state.get("contexts") or []
        blocked = self.kb.blocked_hits(question, rol)
        texto = answer.text.removesuffix(DISCLAIMER).strip()
        citas = []
        for cita in answer.citations:
            doc = self.kb.docs.get(cita.norma_id)
            snippet = next(
                (c.text.split("\n", 1)[-1] for c in contexts if c.norma_id == cita.norma_id and c.section_label == cita.section_label), ""
            )
            citas.append(
                {
                    "doc_id": cita.norma_id,
                    "seccion": cita.section_label,
                    "titulo": doc.titulo if doc else cita.norma_id,
                    "tipo": doc.tipo if doc else "",
                    "fecha": doc.fecha.isoformat() if doc else "",
                    "vigente": doc.vigente if doc else None,
                    "extracto": snippet[:400],
                }
            )
        stale = self.kb.desactualizados()
        advertencias = [
            f"{self.kb.docs[doc_id].titulo} depende de {', '.join(a.modifica + a.deroga)}, que cambió con {a.titulo}: {a.resumen}"
            for doc_id in dict.fromkeys(c["doc_id"] for c in citas)
            for a in stale.get(doc_id, [])
        ]
        seconds = round(time.perf_counter() - start, 2)
        result = {
            "texto": texto,
            "citas": citas,
            "ruta": state.get("route", ""),
            "busqueda": mode,
            "llm": llm_mode,
            "contextos": len(contexts),
            "bloqueados": len(blocked),
            "segundos": seconds,
            "advertencias": advertencias,
            "aviso": DISCLAIMER,
        }
        self.kb.registrar(
            Consulta(
                fecha=datetime.now(SANTIAGO),
                rol=rol,
                pregunta=question,
                ruta=result["ruta"],
                modo=f"{mode} + {llm_mode}",
                citas=[f"{c['doc_id']} · {c['seccion']}" for c in citas],
                bloqueados=len(blocked),
                segundos=seconds,
            )
        )
        return result
