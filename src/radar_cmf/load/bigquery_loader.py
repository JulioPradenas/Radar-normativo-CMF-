from datetime import date
from pathlib import Path

import pandas as pd
from google.cloud import bigquery

from radar_cmf.config import BQ_DATASET_RAW, BQ_LOCATION, CONTENT_FROM_YEAR, GCP_PROJECT
from radar_cmf.models import Chunk, NormaRecord, Obligacion

SCHEMAS_DIR = Path(__file__).parent / "schemas"


def records_to_frames(records: list[NormaRecord], snapshot_date: date, ocr_flags: dict[str, bool]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bronze frames of the full snapshot: one row per norma and one per distinct relation."""
    normas = pd.DataFrame(
        {
            "norma_id": [r.norma_id for r in records],
            "tipo": [r.tipo for r in records],
            "numero": [r.numero for r in records],
            "fecha": [r.fecha for r in records],
            "titulo": [r.titulo for r in records],
            "pdf_url": [r.pdf_url for r in records],
            "vigente_fuente": [r.vigente_fuente for r in records],
            "needs_ocr": [ocr_flags.get(r.norma_id, False) for r in records],
            "content_in_scope": [r.fecha.year >= CONTENT_FROM_YEAR for r in records],
            "snapshot_date": snapshot_date,
        }
    )
    relaciones = pd.DataFrame(
        [
            {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "relation_type": rel.relation_type.value,
                "target_fecha": rel.target_fecha,
                "snapshot_date": snapshot_date,
            }
            for record in records
            for rel in record.relations
        ],
        columns=["source_id", "target_id", "relation_type", "target_fecha", "snapshot_date"],
    ).drop_duplicates(["source_id", "target_id", "relation_type"], ignore_index=True)
    return normas, relaciones


def obligaciones_to_frame(items: list[Obligacion]) -> pd.DataFrame:
    columns = ["obligacion_id", "norma_id", "section_label", "sujeto", "deber", "plazo"]
    rows = [
        {
            "obligacion_id": f"{item.norma_id}#{item.section_label}#{ordinal}",
            "norma_id": item.norma_id,
            "section_label": item.section_label,
            "sujeto": item.sujeto,
            "deber": item.deber,
            "plazo": item.plazo,
        }
        for ordinal, item in enumerate(items, start=1)
    ]
    return pd.DataFrame(rows, columns=columns)


def chunks_to_frame(chunks: list[Chunk]) -> pd.DataFrame:
    columns = ["chunk_id", "norma_id", "section_label", "ordinal", "page_start", "text"]
    return pd.DataFrame([chunk.model_dump() for chunk in chunks], columns=columns)


def load_dataframe(df: pd.DataFrame, table: str, client: bigquery.Client | None = None) -> int:
    """Replace `table` in the raw dataset with `df` (load job WRITE_TRUNCATE; the Sandbox has no DML). Returns rows loaded."""
    client = client or bigquery.Client(project=GCP_PROJECT, location=BQ_LOCATION)
    schema_path = SCHEMAS_DIR / f"{table.removesuffix('_test')}.json"
    job_config = bigquery.LoadJobConfig(
        schema=client.schema_from_json(schema_path), write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE
    )
    client.load_table_from_dataframe(df, f"{GCP_PROJECT}.{BQ_DATASET_RAW}.{table}", job_config=job_config).result()
    return len(df)
