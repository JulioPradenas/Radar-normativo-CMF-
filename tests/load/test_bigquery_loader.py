from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from radar_cmf.config import CONTENT_FROM_YEAR
from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.load.bigquery_loader import chunks_to_frame, load_dataframe, records_to_frames
from radar_cmf.models import Chunk

FIXTURE = Path(__file__).parent.parent / "fixtures" / "cmf_ncg_listing_2026-11-27.html"
SNAPSHOT = date(2026, 11, 28)


@pytest.fixture(scope="module")
def records():
    return parse_listing(FIXTURE.read_text(encoding="utf-8"))


def test_frames_from_fixture(records):
    normas, relaciones = records_to_frames(records, SNAPSHOT, ocr_flags={})
    assert len(normas) == 583
    assert normas["norma_id"].is_unique
    assert list(relaciones.columns) == ["source_id", "target_id", "relation_type", "target_fecha", "snapshot_date"]
    assert not relaciones.duplicated(["source_id", "target_id", "relation_type"]).any()
    assert set(relaciones["relation_type"]) <= {"modifica", "modificada_por", "deroga", "derogada_por"}
    assert (normas["snapshot_date"] == SNAPSHOT).all()


def test_rerun_same_snapshot_is_idempotent(records):
    first = records_to_frames(records, SNAPSHOT, ocr_flags={})
    second = records_to_frames(records, SNAPSHOT, ocr_flags={})
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])


def test_ocr_norma_flagged_in_normas_frame(records):
    scanned_id = records[0].norma_id
    normas, _ = records_to_frames(records, SNAPSHOT, ocr_flags={scanned_id: True})
    normas = normas.set_index("norma_id")
    chunks = chunks_to_frame(
        [Chunk(chunk_id="ncg_1_2026#001", norma_id="ncg_1_2026", section_label="Artículo 1", ordinal=1, page_start=1, text="x")]
    )
    assert bool(normas.loc[scanned_id, "needs_ocr"]) is True
    assert not normas.drop(index=scanned_id)["needs_ocr"].any()
    assert scanned_id not in set(chunks["norma_id"])


def test_content_scope_follows_content_from_year(records):
    normas, _ = records_to_frames(records, SNAPSHOT, ocr_flags={})
    in_scope = normas.loc[normas["content_in_scope"], "norma_id"]
    assert in_scope.str.extract(r"_(\d{4})$")[0].astype(int).ge(CONTENT_FROM_YEAR).all()
    assert len(in_scope) == sum(record.fecha.year >= CONTENT_FROM_YEAR for record in records)


def test_chunks_frame_columns():
    frame = chunks_to_frame(
        [Chunk(chunk_id="ncg_1_2026#001", norma_id="ncg_1_2026", section_label="Artículo 1", ordinal=1, page_start=1, text="x")]
    )
    assert list(frame.columns) == ["chunk_id", "norma_id", "section_label", "ordinal", "page_start", "text"]


@pytest.mark.gcp
def test_load_dataframe_truncates():
    from google.cloud import bigquery

    from radar_cmf.config import BQ_DATASET_RAW, BQ_LOCATION, GCP_PROJECT

    frame = pd.DataFrame(
        {
            "chunk_id": ["a#001", "b#001"],
            "norma_id": ["a", "b"],
            "section_label": ["x", "y"],
            "ordinal": [1, 1],
            "page_start": [1, 1],
            "text": ["t", "u"],
        }
    )
    client = bigquery.Client(project=GCP_PROJECT, location=BQ_LOCATION)
    assert load_dataframe(frame, "raw_chunks_test", client) == 2
    assert load_dataframe(frame.head(1), "raw_chunks_test", client) == 1
    rows = list(client.query(f"SELECT COUNT(*) AS n FROM `{GCP_PROJECT}.{BQ_DATASET_RAW}.raw_chunks_test`").result())
    assert rows[0].n == 1
    client.delete_table(f"{GCP_PROJECT}.{BQ_DATASET_RAW}.raw_chunks_test")
