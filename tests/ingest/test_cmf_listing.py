from datetime import date
from pathlib import Path

import pytest

from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.models import NormaRecord, RelationType

FIXTURE = Path(__file__).parents[1] / "fixtures" / "cmf_ncg_listing_2026-11-27.html"


@pytest.fixture(scope="module")
def records() -> list[NormaRecord]:
    return parse_listing(FIXTURE.read_text(encoding="utf-8"))


def test_parses_all_rows(records):
    assert len(records) == 583
    assert len({r.norma_id for r in records}) == 583


def test_latest_norma(records):
    ncg_583 = next(r for r in records if r.norma_id == "ncg_583_2026")
    assert ncg_583.fecha == date(2026, 11, 27)
    assert ncg_583.pdf_url == "https://www.cmfchile.cl/normativa/ncg_583_2026.pdf"
    assert ncg_583.vigente_fuente is True
    assert ncg_583.relations == []


def test_multiple_refs_ignore_portal_anchors(records):
    ncg_571 = next(r for r in records if r.numero == 571)
    targets = [rel.target_id for rel in ncg_571.relations if rel.relation_type == RelationType.MODIFICA]
    assert targets == ["ncg_431_2019", "ncg_352_2013", "cir_1816_2006"]
    assert [rel.target_fecha for rel in ncg_571.relations if rel.relation_type == RelationType.MODIFICA] == [
        date(2019, 2, 12),
        date(2013, 10, 21),
        date(2006, 10, 26),
    ]


def test_no_vigente_and_derogada_por(records):
    ncg_494 = next(r for r in records if r.norma_id == "ncg_494_2023")
    assert ncg_494.vigente_fuente is False
    assert ("ncg_502_2024", RelationType.DEROGADA_POR) in {(x.target_id, x.relation_type) for x in ncg_494.relations}


def test_source_counts_match_spec(records):
    assert sum(not r.vigente_fuente for r in records) == 189
    assert sum(any(x.relation_type == RelationType.DEROGADA_POR for x in r.relations) for r in records) == 156
    assert sum(any(x.relation_type == RelationType.MODIFICA for x in r.relations) for r in records) == 299


def test_rows_without_pdf_get_derived_id(records):
    no_pdf = [r for r in records if r.pdf_url is None]
    assert len(no_pdf) == 3
    assert all(r.norma_id == f"ncg_{r.numero}_{r.fecha.year}" for r in no_pdf)


def test_other_prefixes_kept(records):
    prefixes = {rel.target_id.split("_")[0] for r in records for rel in r.relations}
    assert prefixes >= {"ncg", "cir", "ofc", "ofo"}
