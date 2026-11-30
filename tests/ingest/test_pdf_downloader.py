from datetime import date
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import responses

from radar_cmf.ingest import cmf_listing
from radar_cmf.ingest.cmf_listing import CmfBlockedError
from radar_cmf.ingest.pdf_downloader import download_pdfs
from radar_cmf.models import NormaRecord

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def make_record(numero: int, year: int = 2026, with_pdf: bool = True) -> NormaRecord:
    norma_id = f"ncg_{numero}_{year}"
    return NormaRecord(
        norma_id=norma_id,
        tipo="NCG",
        numero=numero,
        fecha=date(year, 11, 27),
        titulo="TITULO",
        pdf_url=f"https://www.cmfchile.cl/normativa/{norma_id}.pdf" if with_pdf else None,
        vigente_fuente=True,
        relations=[],
    )


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    monkeypatch.setattr(cmf_listing, "_retry_sleep", lambda seconds: None)


@responses.activate
def test_download_skips_existing(tmp_path: Path):
    (tmp_path / "ncg_583_2026.pdf").write_bytes(PDF_BYTES)
    [result] = download_pdfs([make_record(583)], tmp_path, sleep=Mock())
    assert result.status == "skipped"
    assert result.path == tmp_path / "ncg_583_2026.pdf"
    assert len(responses.calls) == 0


@responses.activate
def test_download_redownloads_empty_file(tmp_path: Path):
    (tmp_path / "ncg_583_2026.pdf").write_bytes(b"")
    responses.add(responses.GET, make_record(583).pdf_url, body=PDF_BYTES, status=200)
    [result] = download_pdfs([make_record(583)], tmp_path, sleep=Mock())
    assert result.status == "downloaded"
    assert (tmp_path / "ncg_583_2026.pdf").read_bytes() == PDF_BYTES


@responses.activate
def test_download_saves_pdf_and_hash(tmp_path: Path):
    responses.add(responses.GET, make_record(583).pdf_url, body=PDF_BYTES, status=200)
    [result] = download_pdfs([make_record(583)], tmp_path, sleep=Mock())
    assert result.status == "downloaded"
    assert result.sha256 is not None
    assert len(result.sha256) == 64
    assert not list(tmp_path.glob("*.part"))


@responses.activate
def test_download_rejects_non_pdf(tmp_path: Path):
    responses.add(responses.GET, make_record(583).pdf_url, body="<html>error</html>", status=200)
    [result] = download_pdfs([make_record(583)], tmp_path, sleep=Mock())
    assert result.status == "failed"
    assert result.error
    assert list(tmp_path.iterdir()) == []


@responses.activate
def test_download_http_error_is_failed_not_raised(tmp_path: Path):
    responses.add(responses.GET, make_record(583).pdf_url, status=404)
    responses.add(responses.GET, make_record(582).pdf_url, body=PDF_BYTES, status=200)
    results = download_pdfs([make_record(583), make_record(582)], tmp_path, sleep=Mock())
    assert [r.status for r in results] == ["failed", "downloaded"]


@responses.activate
def test_download_blocked_aborts_run(tmp_path: Path):
    responses.add(responses.GET, make_record(583).pdf_url, status=403)
    with pytest.raises(CmfBlockedError):
        download_pdfs([make_record(583), make_record(582)], tmp_path, sleep=Mock())
    assert len(responses.calls) == 1


@responses.activate
def test_download_records_without_pdf_are_skipped(tmp_path: Path):
    [result] = download_pdfs([make_record(1, 1990, with_pdf=False)], tmp_path, sleep=Mock())
    assert result.status == "skipped"
    assert result.path is None
    assert len(responses.calls) == 0


@responses.activate
def test_download_sleeps_between_requests_only(tmp_path: Path):
    (tmp_path / "ncg_581_2026.pdf").write_bytes(PDF_BYTES)
    for numero in (583, 582):
        responses.add(responses.GET, make_record(numero).pdf_url, body=PDF_BYTES, status=200)
    sleep = Mock()
    download_pdfs([make_record(583), make_record(581), make_record(582)], tmp_path, sleep=sleep)
    assert sleep.call_args_list == [call(2.0)]
