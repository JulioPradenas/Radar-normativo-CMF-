"""Base de conocimiento del demo: normas (ficticias) + documentos internos de una corredora ficticia, con permisos por rol.

Reusa las piezas del radar: chunks por sección, BM25 en español, fusión RRF, grafo de normas y el agente LangGraph con citas validadas.
Todo vive en memoria (el corpus es chico); los embeddings se guardan en un caché JSON por hash de texto.
"""

import hashlib
import re
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from radar_cmf.agent.graph_repo import InMemoryGraphRepo
from radar_cmf.models import Chunk, NormaRecord, Relation, RelationType, ScoredChunk
from radar_cmf.retrieval.bm25_index import Bm25Index

CORPUS_DIR = Path(__file__).parent / "corpus"
FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
SECTION = re.compile(r"^## +(.+)$", re.MULTILINE)
SANTIAGO = ZoneInfo("America/Santiago")

ROLES: dict[str, str] = {
    "comercial": "Ejecutivo comercial",
    "operaciones": "Operaciones",
    "compliance": "Cumplimiento",
    "gerencia": "Gerencia",
}


@dataclass
class Document:
    doc_id: str
    titulo: str
    tipo: str
    fecha: date
    roles: set[str]
    area: str = ""
    version: str = ""
    vigente: bool = True
    normas: list[str] = field(default_factory=list)
    modifica: list[str] = field(default_factory=list)
    deroga: list[str] = field(default_factory=list)
    resumen: str = ""
    origen: str = "corpus"
    chunks: list[Chunk] = field(default_factory=list)

    @property
    def es_norma(self) -> bool:
        return self.tipo == "NCG"

    def visible_para(self, rol: str) -> bool:
        return "todos" in self.roles or rol in self.roles


def _split_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_document(text: str, origen: str = "corpus") -> Document:
    match = FRONTMATTER.match(text)
    if not match:
        raise ValueError("el documento no tiene encabezado YAML (--- ... ---)")
    meta = dict(line.split(": ", 1) for line in match.group(1).splitlines() if ": " in line)
    body = text[match.end() :]
    doc = Document(
        doc_id=meta["doc_id"],
        titulo=meta["titulo"],
        tipo=meta.get("tipo", "Documento"),
        fecha=date.fromisoformat(meta["fecha"]),
        roles=set(_split_list(meta.get("roles", "todos"))),
        area=meta.get("area", "CMF" if meta.get("tipo") == "NCG" else ""),
        version=meta.get("version", ""),
        vigente=meta.get("vigente", "true").lower() == "true",
        normas=_split_list(meta.get("normas", "")),
        modifica=_split_list(meta.get("modifica", "")),
        deroga=_split_list(meta.get("deroga", "")),
        resumen=meta.get("resumen", ""),
        origen=origen,
    )
    doc.chunks = chunk_body(doc.doc_id, body, doc.titulo)
    return doc


def chunk_body(doc_id: str, body: str, titulo: str = "") -> list[Chunk]:
    """Una sección `##` = un chunk, igual que el chunker del radar (artículo/sección). Sin secciones, el texto entero es un chunk.

    Cada chunk parte con «título · sección» en su primera línea: así BM25 y los embeddings saben de qué documento viene.
    """
    headers = list(SECTION.finditer(body))
    if not headers:
        text = f"{titulo} · Documento completo\n{body.strip()}"
        return [Chunk(chunk_id=f"{doc_id}#0", norma_id=doc_id, section_label="Documento completo", ordinal=0, page_start=1, text=text)]
    chunks = []
    for ordinal, header in enumerate(headers):
        end = headers[ordinal + 1].start() if ordinal + 1 < len(headers) else len(body)
        label = header.group(1).strip()
        content = body[header.end() : end].strip()
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}#{ordinal}",
                norma_id=doc_id,
                section_label=label,
                ordinal=ordinal,
                page_start=1,
                text=f"{titulo} · {label}\n{content}",
            )
        )
    return chunks


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


@dataclass
class Alerta:
    fecha: datetime
    norma_id: str
    titulo: str
    resumen: str
    modifica: list[str]
    deroga: list[str]
    impactados: list[dict]


@dataclass
class Consulta:
    fecha: datetime
    rol: str
    pregunta: str
    ruta: str
    modo: str
    citas: list[str]
    bloqueados: int
    segundos: float


class KnowledgeBase:
    def __init__(self, embed_fn=None, corpus_dir: Path = CORPUS_DIR) -> None:
        self.corpus_dir = corpus_dir
        self.embed_fn = embed_fn  # (texts, task_type) -> list[list[float]] | None
        self.lock = threading.RLock()
        self.vectors: dict[str, np.ndarray] = {}
        self.embedding_status = "sin clave de Gemini: búsqueda solo BM25" if embed_fn is None else "pendiente"
        self.reset()

    # ---------- carga y estado ----------

    def reset(self) -> None:
        with self.lock:
            self.docs: dict[str, Document] = {}
            for folder in ("normas", "internos"):
                for path in sorted((self.corpus_dir / folder).glob("*.md")):
                    doc = parse_document(path.read_text(encoding="utf-8"))
                    self.docs[doc.doc_id] = doc
            self.staged = {
                doc.doc_id: doc
                for doc in (
                    parse_document(p.read_text(encoding="utf-8"), "radar") for p in sorted((self.corpus_dir / "por_publicar").glob("*.md"))
                )
            }
            self.alertas: list[Alerta] = []
            self.consultas: list[Consulta] = []
            self.actualizado = datetime.now(SANTIAGO)
            self._rebuild()

    def _rebuild(self) -> None:
        self.chunks: list[Chunk] = [chunk for doc in self.docs.values() for chunk in doc.chunks]
        self._bm25_all = Bm25Index.build(self.chunks)
        self._bm25_by_role = {rol: Bm25Index.build([c for c in self.chunks if self.docs[c.norma_id].visible_para(rol)]) for rol in ROLES}
        self.graph = InMemoryGraphRepo(self._norma_records())

    def _norma_records(self) -> list[NormaRecord]:
        records = []
        for doc in self.docs.values():
            if not doc.es_norma:
                continue
            relations = [
                Relation(source_id=doc.doc_id, target_id=t, relation_type=RelationType.MODIFICA, target_fecha=None) for t in doc.modifica
            ]
            relations += [
                Relation(source_id=doc.doc_id, target_id=t, relation_type=RelationType.DEROGA, target_fecha=None) for t in doc.deroga
            ]
            numero = int(doc.doc_id.split("_")[1])
            records.append(
                NormaRecord(
                    norma_id=doc.doc_id,
                    tipo="NCG",
                    numero=numero,
                    fecha=doc.fecha,
                    titulo=doc.titulo,
                    pdf_url=None,
                    vigente_fuente=doc.vigente,
                    relations=relations,
                )
            )
        return records

    # ---------- embeddings ----------

    def ensure_embeddings(self) -> None:
        """Calcula los embeddings que falten (en lotes). Si la API falla, el sistema sigue con BM25."""
        if self.embed_fn is None:
            return
        pending = [c for c in self.chunks if text_hash(c.text) not in self.vectors]
        if not pending:
            self.embedding_status = "listo"
            return
        self.embedding_status = f"calculando {len(pending)} embeddings"
        try:
            for start in range(0, len(pending), 50):
                batch = pending[start : start + 50]
                for chunk, vector in zip(batch, self.embed_fn([c.text for c in batch], "RETRIEVAL_DOCUMENT"), strict=True):
                    self.vectors[text_hash(chunk.text)] = np.asarray(vector, dtype=np.float32)
            self.embedding_status = "listo"
        except Exception as error:  # el demo no se cae por la API: degrada a BM25
            self.embedding_status = f"error de embeddings ({type(error).__name__}): búsqueda solo BM25"

    @property
    def vector_ready(self) -> bool:
        return bool(self.vectors) and all(text_hash(c.text) in self.vectors for c in self.chunks)

    # ---------- búsqueda con permisos ----------

    def allowed_chunks(self, rol: str) -> list[Chunk]:
        return [c for c in self.chunks if self.docs[c.norma_id].visible_para(rol)]

    def bm25(self, rol: str | None):
        return self._bm25_all if rol is None else self._bm25_by_role[rol]

    def vector_search(self, query_vector: np.ndarray, rol: str | None, k: int) -> list[ScoredChunk]:
        pool = self.chunks if rol is None else self.allowed_chunks(rol)
        pool = [c for c in pool if text_hash(c.text) in self.vectors]
        if not pool:
            return []
        matrix = np.stack([self.vectors[text_hash(c.text)] for c in pool])
        scores = matrix @ (query_vector / np.linalg.norm(query_vector))
        order = np.argsort(-scores)[:k]
        return [
            ScoredChunk(
                chunk_id=pool[i].chunk_id,
                norma_id=pool[i].norma_id,
                section_label=pool[i].section_label,
                text=pool[i].text,
                score=float(scores[i]),
            )
            for i in order
        ]

    def blocked_hits(self, query: str, rol: str, k: int = 6) -> list[str]:
        """Documentos relevantes para la pregunta que el rol no puede ver (solo se informa el conteo, nunca el contenido)."""
        hits = self._bm25_all.search(query, k)
        return sorted({h.norma_id for h in hits if not self.docs[h.norma_id].visible_para(rol)})

    # ---------- actualización en vivo ----------

    def add_document(self, doc: Document) -> Document:
        with self.lock:
            self.docs[doc.doc_id] = doc
            self.actualizado = datetime.now(SANTIAGO)
            self._rebuild()
        self.ensure_embeddings()
        return doc

    def publicar(self, norma_id: str) -> Alerta:
        doc = self.staged.pop(norma_id, None)
        if doc is None:
            raise KeyError(norma_id)
        with self.lock:
            for target in doc.deroga:
                if target in self.docs:
                    self.docs[target].vigente = False
            self.add_document(doc)
            afectadas = set(doc.modifica) | set(doc.deroga)
            impactados = [
                {
                    "doc_id": d.doc_id,
                    "titulo": d.titulo,
                    "area": d.area,
                    "por": sorted(afectadas & set(d.normas)),
                }
                for d in self.docs.values()
                if not d.es_norma and afectadas & set(d.normas)
            ]
            alerta = Alerta(
                fecha=datetime.now(SANTIAGO),
                norma_id=doc.doc_id,
                titulo=doc.titulo,
                resumen=doc.resumen,
                modifica=doc.modifica,
                deroga=doc.deroga,
                impactados=impactados,
            )
            self.alertas.insert(0, alerta)
            return alerta

    def desactualizados(self) -> dict[str, list[Alerta]]:
        """Documentos internos que dependen de una norma modificada o derogada después de su última versión."""
        found: dict[str, list[Alerta]] = {}
        for alerta in self.alertas:
            for item in alerta.impactados:
                doc = self.docs.get(item["doc_id"])
                if doc and doc.fecha < alerta.fecha.date():
                    found.setdefault(doc.doc_id, []).append(alerta)
        return found

    def registrar(self, consulta: Consulta) -> None:
        with self.lock:
            self.consultas.insert(0, consulta)
            del self.consultas[200:]
