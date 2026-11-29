from datetime import date
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from radar_cmf.config import CONTENT_FROM_YEAR, DATA_DIR, EMBEDDING_MODEL, LEYES_BASE
from radar_cmf.embed.embedder import GeminiEmbedder, embed_chunks
from radar_cmf.ingest.cmf_listing import fetch_listing, parse_listing
from radar_cmf.ingest.leychile import fetch_ley_xml
from radar_cmf.ingest.pdf_downloader import download_pdfs
from radar_cmf.load.bigquery_loader import chunks_to_frame, load_dataframe, records_to_frames
from radar_cmf.load.content import build_corpus, no_ocr
from radar_cmf.models import NormaRecord
from radar_cmf.parse.ocr import ocr_pages

SNAPSHOT_FIELDS = ("norma_id", "tipo", "numero", "fecha", "titulo", "pdf_url", "vigente_fuente")

app = typer.Typer(help="Radar normativo CMF", no_args_is_help=True)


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
