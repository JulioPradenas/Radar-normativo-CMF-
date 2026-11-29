from pathlib import Path

from radar_cmf.config import LEYES_BASE
from radar_cmf.evaluation.retrieval_eval import load_golden_set
from radar_cmf.ingest.cmf_listing import parse_listing

FIXTURE = Path(__file__).parent.parent / "fixtures" / "cmf_ncg_listing_2026-11-27.html"
GOLDEN = Path(__file__).parent.parent.parent / "eval" / "golden_set.yaml"


def test_golden_set_valid():
    items = load_golden_set(GOLDEN)
    known = {r.norma_id for r in parse_listing(FIXTURE.read_text(encoding="utf-8"))} | set(LEYES_BASE)
    assert 20 <= len(items) <= 40
    assert sum(i.route == "grafo" for i in items) >= 10 and sum(i.route == "contenido" for i in items) >= 10
    assert len({i.id for i in items}) == len(items)
    assert all(set(i.expected_norma_ids) <= known and i.expected_sections for i in items)
