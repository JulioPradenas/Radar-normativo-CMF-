from datetime import date
from pathlib import Path

from radar_cmf.cadencia.panel import cadence_from_records, format_cadencia_markdown
from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.models import NormaRecord

FIXTURE = Path(__file__).parent.parent / "fixtures" / "cmf_ncg_listing_2026-11-27.html"


def rec(numero: int, fecha: date) -> NormaRecord:
    return NormaRecord(
        norma_id=f"ncg_{numero}_{fecha.year}",
        tipo="NCG",
        numero=numero,
        fecha=fecha,
        titulo=f"NCG {numero}",
        pdf_url=None,
        vigente_fuente=True,
        relations=[],
    )


def test_cadence_counts_year_and_peak_month():
    records = [
        rec(1, date(2020, 6, 1)),
        rec(2, date(2020, 6, 15)),
        rec(3, date(2021, 1, 1)),
    ]
    report = cadence_from_records(records, date(2026, 11, 28), window_start=2020)
    assert report.by_year == {2020: 2, 2021: 1}
    assert report.peak is not None and (report.peak.year, report.peak.month, report.peak.count) == (2020, 6, 2)
    assert report.window_mean == 1.5


def test_markdown_names_peak_and_years():
    report = cadence_from_records([rec(1, date(2022, 4, 1)), rec(2, date(2022, 4, 2))], date(2026, 11, 28))
    text = format_cadencia_markdown(report)
    assert "abril 2022" in text and "| 2022 | 2 |" in text and "6 NCG en un mes" in text


def test_fixture_year_counts_match_readme_window():
    records = parse_listing(FIXTURE.read_text(encoding="utf-8"))
    report = cadence_from_records(records, date(2026, 11, 27))
    expected = {2019: 6, 2020: 17, 2021: 12, 2022: 28, 2023: 10, 2024: 29, 2025: 28, 2026: 26}
    assert {year: report.by_year[year] for year in expected} == expected
    assert report.total == 583
    assert report.peak is not None and (report.peak.year, report.peak.month, report.peak.count) == (2022, 4, 8)
