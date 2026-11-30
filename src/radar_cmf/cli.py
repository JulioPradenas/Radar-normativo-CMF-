import json
from datetime import date
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from radar_cmf.agent.citations import Answer
from radar_cmf.agent.graph import build_agent
from radar_cmf.agent.graph_repo import BigQueryGraphRepo
from radar_cmf.agent.obligation_repo import InMemoryObligationRepo
from radar_cmf.agent.router import route_question
from radar_cmf.config import CONTENT_FROM_YEAR, DATA_DIR, EMBEDDING_MODEL, LEYES_BASE
from radar_cmf.embed.embedder import GeminiEmbedder, embed_chunks
from radar_cmf.evaluation.judge_eval import run_judge
from radar_cmf.evaluation.obligations_eval import ObligationMetrics, evaluate_obligaciones, load_golden_obligaciones
from radar_cmf.evaluation.relations_eval import RelationMetrics, discrepancies, evaluate_relations, truth_from_records
from radar_cmf.evaluation.report import write_report
from radar_cmf.evaluation.retrieval_eval import GoldenItem, citation_exact_match, load_golden_set, run_retrieval_eval
from radar_cmf.extraction.obligations import ExtractedObligaciones, extract_obligations
from radar_cmf.extraction.relations import ExtractedRelations, extract_relations
from radar_cmf.ingest.cmf_listing import fetch_listing, parse_listing
from radar_cmf.ingest.leychile import fetch_ley_xml
from radar_cmf.ingest.pdf_downloader import download_pdfs
from radar_cmf.llm.client import GeminiClient
from radar_cmf.load.bigquery_loader import chunks_to_frame, load_dataframe, obligaciones_to_frame, records_to_frames
from radar_cmf.load.content import build_corpus, no_ocr
from radar_cmf.models import NormaRecord, Obligacion
from radar_cmf.parse.ocr import load_pages, ocr_pages
from radar_cmf.retrieval.bm25_index import Bm25Index
from radar_cmf.retrieval.hybrid import HybridRetriever
from radar_cmf.retrieval.vector_search import vector_search

SNAPSHOT_FIELDS = ("norma_id", "tipo", "numero", "fecha", "titulo", "pdf_url", "vigente_fuente")

app = typer.Typer(help="Radar normativo CMF", no_args_is_help=True)
eval_app = typer.Typer(help="Evaluaciones", no_args_is_help=True)
extract_app = typer.Typer(help="Extracciones", no_args_is_help=True)
app.add_typer(eval_app, name="eval")
app.add_typer(extract_app, name="extract")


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
    obligaciones = _cached_obligaciones(data_dir)
    typer.echo(f"raw_obligaciones: {load_dataframe(obligaciones_to_frame(obligaciones), 'raw_obligaciones')} filas")
    typer.echo(f"{sum(ocr_flags.values())} normas en alcance sin texto utilizable (needs_ocr)")


@app.command()
def embed(data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR) -> None:
    """Calcula embeddings (Gemini) de los chunks (caché en disco por modelo, reanudable) y los carga a BigQuery."""
    _, records = _latest_snapshot(data_dir)
    chunks, _ = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))
    cache_path = data_dir / "cache" / f"embeddings_{EMBEDDING_MODEL.rsplit('/', 1)[-1]}.parquet"
    frame = embed_chunks(chunks, GeminiEmbedder(), cache_path)
    typer.echo(f"raw_embeddings: {load_dataframe(frame, 'raw_embeddings')} filas")


def _cached_obligaciones(data_dir: Path) -> list[Obligacion]:
    cache_dir = data_dir / "cache" / "obligaciones"
    if not cache_dir.exists():
        return []
    items: list[Obligacion] = []
    for path in sorted(cache_dir.glob("*.json")):
        items.extend(ExtractedObligaciones.model_validate_json(path.read_text()).obligaciones)
    return items


def build_default_agent(data_dir: Path):
    _, records = _latest_snapshot(data_dir)
    chunks, _ = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))
    embedder = GeminiEmbedder()
    retriever = HybridRetriever(Bm25Index.build(chunks), lambda query, k: vector_search(query, embedder, k))
    return build_agent(retriever, GeminiClient(), BigQueryGraphRepo(), InMemoryObligationRepo(_cached_obligaciones(data_dir)))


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


@app.command()
def servir(
    host: Annotated[str, typer.Option(help="Host")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Puerto")] = 8000,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
) -> None:
    """API local: POST /preguntar, GET /novedades, GET /alertas, GET /cadencia, GET /consolidado, GET /salud."""
    import uvicorn
    from fastapi import HTTPException

    from radar_cmf.api.app import create_app
    from radar_cmf.api.novedades import novedades_from_records

    agent = build_default_agent(data_dir)

    def ask(pregunta: str) -> Answer:
        return agent.invoke({"question": pregunta})["answer"]

    def list_novedades(desde: int, limit: int):
        try:
            snapshot_date, records = _latest_snapshot(data_dir)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=404, detail="No hay snapshot local. Corre `radar ingest`.") from error
        return novedades_from_records(records, snapshot_date, desde, limit)

    def alertas_fn():
        from radar_cmf.alerts.digest import diff_snapshots, load_alert_inputs

        try:
            from_date, previous, to_date, current = load_alert_inputs(data_dir)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="No hay snapshot local. Corre `radar ingest`.") from error
        return diff_snapshots(previous, current, from_date, to_date)

    def cadencia_fn():
        from radar_cmf.cadencia.panel import cadence_from_records

        try:
            snapshot_date, records = _latest_snapshot(data_dir)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=404, detail="No hay snapshot local. Corre `radar ingest`.") from error
        return cadence_from_records(records, snapshot_date)

    def consolidado_fn(norma_id: str, articulo: str | None):
        from radar_cmf.consolidado.join import consolidate_articles

        return consolidate_articles(_local_chunks(data_dir), norma_id=norma_id, articulo=articulo)

    uvicorn.run(
        create_app(ask, list_novedades, alertas=alertas_fn, cadencia=cadencia_fn, consolidado=consolidado_fn),
        host=host,
        port=port,
    )


def _local_chunks(data_dir: Path):
    from radar_cmf.load.content import build_corpus

    try:
        _, records = _latest_snapshot(data_dir)
    except (ValueError, FileNotFoundError):
        records = []
    return build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))[0]


@app.command()
def consolidado(
    norma_id: Annotated[str, typer.Option(help="p. ej. ley_21521")],
    articulo: Annotated[str | None, typer.Option(help='p. ej. "Artículo 19"')] = None,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Une chunks (parte n) de una norma en texto por artículo y escribe reports/consolidado_*.md."""
    from radar_cmf.consolidado.join import consolidate_articles, format_consolidado_markdown

    articles = consolidate_articles(_local_chunks(data_dir), norma_id=norma_id, articulo=articulo)
    if not articles:
        raise typer.BadParameter("No hay texto consolidado para esa norma o artículo.")
    reports_dir.mkdir(parents=True, exist_ok=True)
    slug = articulo.replace(" ", "_") if articulo else "todos"
    path = reports_dir / f"consolidado_{norma_id}_{slug}.md"
    path.write_text(format_consolidado_markdown(articles), encoding="utf-8")
    typer.echo(f"{path}: {len(articles)} artículo(s)")


@app.command()
def cadencia(
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Cuenta NCG por año y el mes pico; escribe reports/cadencia.md."""
    from radar_cmf.cadencia.panel import cadence_from_records, format_cadencia_markdown

    snapshot_date, records = _latest_snapshot(data_dir)
    report = cadence_from_records(records, snapshot_date)
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "cadencia.md"
    path.write_text(format_cadencia_markdown(report), encoding="utf-8")
    peak = "sin pico" if report.peak is None else f"{report.peak.label} ({report.peak.count})"
    typer.echo(f"{path}: {report.total} NCG; pico {peak}")


@app.command()
def alertas(
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Compara los dos últimos snapshots (o 7 días si hay uno solo) y escribe reports/alerta_*.md."""
    from radar_cmf.alerts.digest import diff_snapshots, format_alert_markdown, load_alert_inputs

    from_date, previous, to_date, current = load_alert_inputs(data_dir)
    digest = diff_snapshots(previous, current, from_date, to_date)
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"alerta_{to_date.isoformat()}.md"
    path.write_text(format_alert_markdown(digest), encoding="utf-8")
    typer.echo(
        f"{path}: {len(digest.nuevas)} nuevas, {len(digest.dejaron_de_vigir)} dejaron de vigir, "
        f"{len(digest.relaciones_nuevas)} relaciones nuevas"
    )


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


@extract_app.command("obligaciones")
def extract_obligaciones_cmd(
    norma_id: Annotated[str | None, typer.Option(help="Solo esta norma (p. ej. ley_21521)")] = None,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
) -> None:
    """Extrae obligaciones (caché por norma_id). El prompt prioriza artículos con deber/plazo."""
    chunks = _local_chunks(data_dir)
    if norma_id is not None:
        chunks = [chunk for chunk in chunks if chunk.norma_id == norma_id]
    cache_dir = data_dir / "cache" / "obligaciones"
    cache_dir.mkdir(parents=True, exist_ok=True)
    by_norma: dict[str, list] = {}
    for chunk in chunks:
        by_norma.setdefault(chunk.norma_id, []).append(chunk)
    llm = None
    for nid, group in by_norma.items():
        path = cache_dir / f"{nid}.json"
        if path.exists():
            continue
        llm = llm or GeminiClient()
        items = extract_obligations(group, llm)
        path.write_text(ExtractedObligaciones(obligaciones=items).model_dump_json())
        typer.echo(f"{nid}: {len(items)} obligaciones")
    typer.echo(f"caché en {cache_dir}")


@eval_app.command("obligaciones")
def eval_obligaciones_cmd(
    golden: Annotated[Path, typer.Option(help="Golden de obligaciones")] = Path("eval/golden_obligaciones.yaml"),
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Compara obligaciones extraídas (caché) con el golden de la Ley 21.521."""
    metrics = evaluate_obligaciones(_cached_obligaciones(data_dir), load_golden_obligaciones(golden))
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "obligaciones_eval.json").write_text(metrics.model_dump_json())
    typer.echo(
        f"obligaciones: precisión {metrics.precision:.2f}, recall {metrics.recall:.2f}, F1 {metrics.f1:.2f} "
        f"[{metrics.ci_f1[0]:.2f}-{metrics.ci_f1[1]:.2f}], golden {metrics.n_golden}, predichas {metrics.n_predicted}"
    )


GOLDEN_PATH = Path("eval/golden_set.yaml")


def _golden(path: Path) -> list[GoldenItem]:
    return load_golden_set(path)


def _cached_vector_fn(embedder: GeminiEmbedder, candidates: int = 30):
    cache: dict[str, list] = {}

    def search(query: str, k: int):
        if query not in cache:
            cache[query] = vector_search(query, embedder, candidates)
        return cache[query][:k]

    return search


def _retrievers(chunks) -> dict[str, HybridRetriever]:
    bm25, vector_fn = Bm25Index.build(chunks), _cached_vector_fn(GeminiEmbedder())
    return {mode: HybridRetriever(bm25, vector_fn, mode=mode) for mode in ("bm25", "vector", "hybrid")}


@eval_app.command("retrieval")
def eval_retrieval(
    golden: Annotated[Path, typer.Option(help="Golden set")] = GOLDEN_PATH,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """recall@k por modo (bm25/vector/hybrid), accuracy del router y exact match de citas del agente."""
    items = _golden(golden)
    _, records = _latest_snapshot(data_dir)
    chunks, _ = build_corpus(records, data_dir / "pdfs", _ley_xmls(data_dir))
    retrievers = _retrievers(chunks)
    reports_dir.mkdir(parents=True, exist_ok=True)
    frame = run_retrieval_eval(items, retrievers)
    frame.to_csv(reports_dir / "retrieval_eval.csv", index=False)

    cache_path = data_dir / "cache" / "eval_answers.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    agent = build_agent(retrievers["hybrid"], GeminiClient(), BigQueryGraphRepo())
    for item in items:
        if item.id not in cache:
            state = agent.invoke({"question": item.question})
            cache[item.id] = {"answer": state["answer"].model_dump(), "contexts": [c.text for c in state["contexts"]]}
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, ensure_ascii=False))
    router = sum(route_question(i.question)[0] == i.route for i in items) / len(items)
    match = sum(citation_exact_match(Answer(**cache[i.id]["answer"]), i.expected_sections) for i in items) / len(items)
    (reports_dir / "agente_eval.json").write_text(json.dumps({"router_accuracy": router, "citation_exact_match": match}, indent=2))
    typer.echo(frame.pivot_table(index=["level", "mode"], columns="k", values="recall").round(2).to_string())
    typer.echo(f"router accuracy {router:.2f}; exact match de citas {match:.2f}")


@eval_app.command("ragas")
def eval_ragas(
    golden: Annotated[Path, typer.Option(help="Golden set")] = GOLDEN_PATH,
    data_dir: Annotated[Path, typer.Option(help="Carpeta de datos locales")] = DATA_DIR,
    reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports"),
) -> None:
    """Juez LLM estilo RAGAS (faithfulness, answer_relevancy, context_precision) sobre las preguntas de contenido."""
    cache = json.loads((data_dir / "cache" / "eval_answers.json").read_text())
    samples = [
        {
            "question": i.question,
            "reference": i.reference_answer,
            "answer": cache[i.id]["answer"]["text"],
            "contexts": cache[i.id]["contexts"],
        }
        for i in _golden(golden)
        if i.route == "contenido"
    ]
    frame = run_judge(samples, GeminiClient())
    frame.to_csv(reports_dir / "ragas_eval.csv", index=False)
    typer.echo(frame.round(2).to_string(index=False))


@eval_app.command("report")
def eval_report(reports_dir: Annotated[Path, typer.Option(help="Carpeta de reportes")] = Path("reports")) -> None:
    """Arma reports/eval_report.md con los resultados ya calculados."""
    relations = [RelationMetrics(**m) for m in json.loads((reports_dir / "relaciones_eval.json").read_text())]
    agent = json.loads((reports_dir / "agente_eval.json").read_text())
    obligaciones_path = reports_dir / "obligaciones_eval.json"
    obligaciones = ObligationMetrics.model_validate_json(obligaciones_path.read_text()) if obligaciones_path.exists() else None
    write_report(
        reports_dir / "eval_report.md",
        relations,
        pd.read_csv(reports_dir / "retrieval_eval.csv"),
        pd.read_csv(reports_dir / "ragas_eval.csv"),
        agent["router_accuracy"],
        agent["citation_exact_match"],
        obligaciones,
    )
    typer.echo(f"{reports_dir / 'eval_report.md'} escrito")


@eval_app.command("all")
def eval_all(ctx: typer.Context) -> None:
    """Retrieval, juez y reporte (las relaciones se calculan aparte con `eval relaciones`)."""
    for command in (eval_retrieval, eval_ragas, eval_report):
        ctx.invoke(command)
