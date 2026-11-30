"""Muestrea 20 NCG estratificadas por década y mide si sus PDFs tienen capa de texto."""

import random
from collections import defaultdict
from pathlib import Path

import pandas as pd

from radar_cmf.config import DATA_DIR, RANDOM_SEED
from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.ingest.pdf_downloader import download_pdfs
from radar_cmf.models import NormaRecord
from radar_cmf.parse.pdf_text import extract_pages, needs_ocr, text_layer_ratio

SAMPLE_SIZE = 20
OUTPUT = Path("reports/muestreo_ocr.csv")


def stratified_sample(records: list[NormaRecord], size: int, seed: int) -> list[NormaRecord]:
    by_decade: dict[int, list[NormaRecord]] = defaultdict(list)
    for record in records:
        if record.pdf_url is not None:
            by_decade[record.fecha.year // 10 * 10].append(record)
    rng = random.Random(seed)
    decades = sorted(by_decade)
    picked: list[NormaRecord] = []
    pools = {decade: rng.sample(by_decade[decade], len(by_decade[decade])) for decade in decades}
    while len(picked) < size and any(pools.values()):
        for decade in decades:
            if pools[decade] and len(picked) < size:
                picked.append(pools[decade].pop())
    return picked


def main() -> None:
    snapshot = sorted((DATA_DIR / "snapshots").glob("ncg_listing_*.html"))[-1]
    records = parse_listing(snapshot.read_text(encoding="utf-8"))
    sample = stratified_sample(records, SAMPLE_SIZE, RANDOM_SEED)
    pdf_dir = DATA_DIR / "pdfs"
    download_pdfs(sample, pdf_dir)

    rows = []
    for record in sample:
        pages = extract_pages(pdf_dir / f"{record.norma_id}.pdf", record.norma_id)
        rows.append(
            {
                "norma_id": record.norma_id,
                "decada": record.fecha.year // 10 * 10,
                "paginas": len(pages),
                "text_layer_ratio": round(text_layer_ratio(pages), 3),
                "needs_ocr": needs_ocr(pages),
            }
        )
    frame = pd.DataFrame(rows).sort_values(["decada", "norma_id"])
    OUTPUT.parent.mkdir(exist_ok=True)
    frame.to_csv(OUTPUT, index=False)
    print(frame.to_string(index=False))
    print(f"\nneeds_ocr: {frame.needs_ocr.sum()}/{len(frame)} ({frame.needs_ocr.mean():.0%})")


if __name__ == "__main__":
    main()
