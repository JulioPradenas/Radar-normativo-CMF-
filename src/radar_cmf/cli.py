from datetime import date
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from radar_cmf.config import CONTENT_FROM_YEAR, DATA_DIR
from radar_cmf.ingest.cmf_listing import fetch_listing, parse_listing
from radar_cmf.ingest.pdf_downloader import download_pdfs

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
