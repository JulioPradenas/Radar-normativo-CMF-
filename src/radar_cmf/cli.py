import json
from datetime import date
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from radar_cmf.agent.citations import Answer
from radar_cmf.agent.graph import build_agent
from radar_cmf.agent.graph_repo import BigQueryGraphRepo
from radar_cmf.config import CONTENT_FROM_YEAR, DATA_DIR, EMBEDDING_MODEL, LEYES_BASE
from radar_cmf.embed.embedder import GeminiEmbedder, embed_chunks
from radar_cmf.evaluation.relations_eval import discrepancies, evaluate_relations, truth_from_records
from radar_cmf.extraction.relations import ExtractedRelations, extract_relations
from radar_cmf.ingest.cmf_listing import fetch_listing, parse_listing
from radar_cmf.ingest.leychile import fetch_ley_xml
from radar_cmf.ingest.pdf_downloader import download_pdfs
from radar_cmf.llm.client import GeminiClient
from radar_cmf.load.bigquery_loader import chunks_to_frame, load_dataframe, records_to_frames
from radar_cmf.load.content import build_corpus, no_ocr
from radar_cmf.models import NormaRecord
from radar_cmf.parse.ocr import load_pages, ocr_pages
from radar_cmf.retrieval.bm25_index import Bm25Index
from radar_cmf.retrieval.hybrid import HybridRetriever
from radar_cmf.retrieval.vector_search import vector_search

SNAPSHOT_FIELDS = ("norma_id", "tipo", "numero", "fecha", "titulo", "pdf_url", "vigente_fuente")

app = typer.Typer(help="Radar normativo CMF", no_args_is_help=True)
eval_app = typer.Typer(help="Evaluaciones", no_args_is_help=True)
app.add_typer(eval_app, name="eval")


def today() -> date:
    return date.today()


@app.callback()
def main() -> None:
    """Radar normativo CMF."""


@app.command()
def ingest(
    limit: Annotated[int | None, typer.Option(help="Máximo de PDFs a descargar (más recientes primero)")] = None,
    since_year: Annotated[int, typer.Option(help="Solo baja PDFs desde este año; el snapshot es completo")] = CONTENT_FROM_YEAR,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
) -> None:
    """Descarga la tabla de NCG de la CMF, guarda un snapshot y baja los PDFs que falten."""
    snapshot_date = today().isoformat()
    html = fetch_listing("NCG")
    records = parse_listing(html)

    snapshots_dir = data_dir / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    (snapshots_dir / f"ncg_listing_{snapshot_date}.html").write_text(html, encoding="utf-8")
    frame = pd.DataFrame(
        {
            **{field: [getattr(r, field) for r in records] for field in SNAPSHOT_FIELDS},
            "relations_json": [r.model_dump_json(include={"relations"}) for r in records],
        }
    )
    frame.to_parquet(snapshots_dir / f"normas_{snapshot_date}.parquet", index=False)

    to_download = [r for r in records if r.pdf_url is not None and r.fecha.year >= since_year]
    if limit is not None:
        to_download = to_download[:limit]
    results = download_pdfs(to_download, data_dir / "pdfs")
    counts = {status: sum(r.status == status for r in results) for status in ("downloaded", "skipped", "failed")}
    typer.echo(
        f"{len(records)} normas en el snapshot; {counts['downloaded']} descargadas, "
        f"{counts['skipped']} ya existían, {counts['failed']} fallidas"
    )
    for result in results:
        if result.status == "failed":
            typer.echo(f"  fallida: {result.norma_id}: {result.error}")


def _ley_xmls(data_dir: Path) -> dict[str, str]:
    """XML of the base laws, fetched once and cached in data/leyes/."""
    leyes_dir = data_dir / "leyes"
    leyes_dir.mkdir(parents=True, exist_ok=True)
    xmls = {}
    for norma_id, id_norma in LEYES_BASE.items():
        path = leyes_dir / f"{norma_id}.xml"
        if not path.exists():
            path.write_text(fetch_ley_xml(id_norma), encoding="utf-8")
        xmls[norma_id] = path.read_text(encoding="utf-8")
    return xmls


def _latest_snapshot(data_dir: Path) -> tuple[date, list[NormaRecord]]:
    html_path = max((data_dir / "snapshots").glob("ncg_listing_*.html"))
    snapshot_date = date.fromisoformat(html_path.stem.removeprefix("ncg_listing_"))
    return snapshot_date, parse_listing(html_path.read_text(encoding="utf-8"))


@app.command()
def load(
    ocr: Annotated[bool, typer.Option(help="Aplica OCR local a PDFs en alcance sin capa de texto (lento)")] = False,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
) -> None:
    """Carga a BigQuery (bronze) el último snapshot, sus relaciones y los chunks del alcance de contenido."""
    snapshot_date, records = _latest_snapshot(data_dir)
    chunks, ocr_flags = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir), ocr_fn=ocr_pages if ocr else no_ocr)
    normas, relaciones = records_to_frames(records, snapshot_date, ocr_flags)
    for table, frame in (("raw_normas", normas), ("raw_relaciones", relaciones), ("raw_chunks", chunks_to_frame(chunks))):
        typer.echo(f"{table}: {load_dataframe(frame, table)} filas")
    typer.echo(f"{sum(ocr_flags.values())} normas en alcance sin texto utilizable (needs_ocr)")


@app.command()
def embed(data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR) -> None:
    """Calcula embeddings (Gemini) de los chunks (caché en disco por modelo, reanudable) y los carga a BigQuery."""
    _, records = _latest_snapshot(data_dir)
    chunks, _ = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))
    cache_path = data_dir / "cache" / f"embeddings_{EMBEDDING_MODEL.rsplit('/', 1)[-1]}.parquet"
    frame = embed_chunks(chunks, GeminiEmbedder(), cache_path)
    typer.echo(f"raw_embeddings: {load_dataframe(frame, 'raw_embeddings')} filas")


def build_default_agent(data_dir: Path):
    _, records = _latest_snapshot(data_dir)
    chunks, _ = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))
    embedder = GeminiEmbedder()
    retriever = HybridRetriever(Bm25Index.build(chunks), lambda query, k: vector_search(query, embedder, k))
    return build_agent(retriever, GeminiClient(), BigQueryGraphRepo())


@app.command()
def preguntar(
    pregunta: Annotated[str, typer.Argument(help="Pregunta sobre la normativa CMF")],
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
) -> None:
    """Responde con citas validadas (grafo de normas o contenido de las NCG indexadas)."""
    answer: Answer = build_default_agent(data_dir).invoke({"question": pregunta})["answer"]
    typer.echo(answer.text)
    for citation in answer.citations:
        typer.echo(f"  - {citation.norma_id}: {citation.section_label}")


@eval_app.command("relaciones")
def eval_relaciones(
    desde: Annotated[int, typer.Option(help="Año mínimo de las NCG a evaluar")] = CONTENT_FROM_YEAR,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Compara las relaciones que extrae Gemini del PDF con las columnas oficiales de la tabla CMF."""
    _, records = _latest_snapshot(data_dir)
    evaluated = [r for r in records if r.tipo == "NCG" and r.fecha.year >= desde and (data_dir / "pdfs" / f"{r.norma_id}.pdf").exists()]
    cache_dir = data_dir / "cache" / "relaciones"
    cache_dir.mkdir(parents=True, exist_ok=True)
    llm = None
    predictions: dict[str, ExtractedRelations] = {}
    excluded_ocr: set[str] = set()
    for record in evaluated:
        cache_path = cache_dir / f"{record.norma_id}.json"
        if cache_path.exists():
            predictions[record.norma_id] = ExtractedRelations.model_validate_json(cache_path.read_text())
            continue
        pages, _ = load_pages(data_dir / "pdfs" / f"{record.norma_id}.pdf", record.norma_id, no_ocr)
        if not pages:
            excluded_ocr.add(record.norma_id)
            continue
        llm = llm or GeminiClient()
        predictions[record.norma_id] = extract_relations(record.norma_id, pages, llm)
        cache_path.write_text(predictions[record.norma_id].model_dump_json())

    truth = {norma_id: declared for norma_id, declared in truth_from_records(evaluated).items()}
    metrics = evaluate_relations(predictions, truth, excluded_ocr)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "relaciones_eval.json").write_text(json.dumps([m.model_dump() for m in metrics], ensure_ascii=False, indent=2))
    discrepancies(predictions, {k: v for k, v in truth.items() if k not in excluded_ocr}).to_csv(
        reports_dir / "relaciones_discrepancias.csv", index=False
    )
    for m in metrics:
        typer.echo(
            f"{m.relation_type}: precisión {m.precision:.2f}, recall {m.recall:.2f}, F1 {m.f1:.2f} "
            f"[{m.ci_f1[0]:.2f}-{m.ci_f1[1]:.2f}], {m.n_docs} normas, {m.n_excluded_ocr} excluidas por OCR"
        )
