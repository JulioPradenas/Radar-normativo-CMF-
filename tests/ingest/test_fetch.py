import pytest
import requests
import responses

from radar_cmf.config import CMF_LISTING_URL
from radar_cmf.ingest import cmf_listing
from radar_cmf.ingest.cmf_listing import CmfBlockedError, fetch_listing

LISTING_URL = CMF_LISTING_URL.format(tipo="NCG")


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    monkeypatch.setattr(cmf_listing, "_retry_sleep", lambda seconds: None)


@responses.activate
def test_fetch_sends_browser_headers():
    responses.add(responses.GET, LISTING_URL, body="<html></html>", status=200)
    fetch_listing("NCG")
    headers = responses.calls[0].request.headers
    assert "Chrome" in headers["User-Agent"]
    assert headers["Accept-Language"].startswith("es-CL")


@responses.activate
def test_fetch_403_raises_blocked():
    responses.add(responses.GET, LISTING_URL, body="forbidden", status=403)
    with pytest.raises(CmfBlockedError):
        fetch_listing("NCG")
    assert len(responses.calls) == 1


@responses.activate
def test_fetch_retries_5xx():
    responses.add(responses.GET, LISTING_URL, status=503)
    responses.add(responses.GET, LISTING_URL, status=503)
    responses.add(responses.GET, LISTING_URL, body="<html>ok</html>", status=200)
    assert fetch_listing("NCG") == "<html>ok</html>"
    assert len(responses.calls) == 3


@responses.activate
def test_fetch_gives_up_after_three_attempts():
    responses.add(responses.GET, LISTING_URL, status=503)
    with pytest.raises(cmf_listing.ServerError):
        fetch_listing("NCG")
    assert len(responses.calls) == 3


@responses.activate
def test_fetch_retries_timeouts():
    responses.add(responses.GET, LISTING_URL, body=requests.Timeout("slow"))
    responses.add(responses.GET, LISTING_URL, body="<html>ok</html>", status=200)
    assert fetch_listing("NCG") == "<html>ok</html>"
    assert len(responses.calls) == 2
