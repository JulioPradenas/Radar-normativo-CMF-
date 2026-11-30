import hashlib
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel

from radar_cmf.config import REQUEST_DELAY_SECONDS
from radar_cmf.ingest.cmf_listing import ServerError, get_with_retries
from radar_cmf.models import NormaRecord


class DownloadResult(BaseModel):
    norma_id: str
    path: Path | None
    sha256: str | None
    status: Literal["downloaded", "skipped", "failed"]
    error: str | None = None


def download_pdfs(
    records: list[NormaRecord],
    dest_dir: Path,
    session: requests.Session | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[DownloadResult]:
    """Download missing PDFs. A CmfBlockedError is not caught: a blocked run must stop."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    session = session or requests.Session()
    results = []
    made_request = False
    for record in records:
        if record.pdf_url is None:
            results.append(DownloadResult(norma_id=record.norma_id, path=None, sha256=None, status="skipped"))
            continue
        target = dest_dir / f"{record.norma_id}.pdf"
        if target.exists() and target.stat().st_size > 0:
            results.append(DownloadResult(norma_id=record.norma_id, path=target, sha256=None, status="skipped"))
            continue
        if made_request:
            sleep(REQUEST_DELAY_SECONDS)
        made_request = True
        try:
            body = get_with_retries(record.pdf_url, session).content
        except (requests.RequestException, ServerError) as error:
            results.append(DownloadResult(norma_id=record.norma_id, path=None, sha256=None, status="failed", error=str(error)))
            continue
        if not body.startswith(b"%PDF"):
            results.append(DownloadResult(norma_id=record.norma_id, path=None, sha256=None, status="failed", error="response is not a PDF"))
            continue
        partial = target.with_suffix(".part")
        partial.write_bytes(body)
        partial.replace(target)
        results.append(DownloadResult(norma_id=record.norma_id, path=target, sha256=hashlib.sha256(body).hexdigest(), status="downloaded"))
    return results
