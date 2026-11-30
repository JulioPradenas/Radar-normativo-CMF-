from pathlib import Path

import pytest
import responses

from radar_cmf.ingest import cmf_listing
from radar_cmf.ingest.leychile import LEYCHILE_XML_URL, fetch_ley_xml, parse_ley_xml

FIXTURE = Path(__file__).parent.parent / "fixtures" / "leychile_21521.xml"


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    monkeypatch.setattr(cmf_listing, "_retry_sleep", lambda seconds: None)


@responses.activate
def test_fetch_ley_xml_uses_bcn_host_and_browser_headers():
    url = LEYCHILE_XML_URL.format(id_norma=1187323)
    responses.add(responses.GET, url, body="<Norma/>", status=200)
    assert fetch_ley_xml(1187323) == "<Norma/>"
    assert "Chrome" in responses.calls[0].request.headers["User-Agent"]


def test_parse_ley_21521_chunks_by_article():
    chunks = parse_ley_xml(FIXTURE.read_text(encoding="utf-8"), "ley_21521")
    assert [chunk.section_label for chunk in chunks[:2]] == ["Artículo 1", "Artículo 2"]
    base_labels = {chunk.section_label.split(" (parte")[0] for chunk in chunks}
    assert len(base_labels) == 55
    assert all(chunk.norma_id == "ley_21521" and chunk.text.strip() for chunk in chunks)
    assert chunks[0].text.startswith("Artículo 1.- Objetivos de la ley")
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
