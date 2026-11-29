from radar_cmf.agent.citations import Answer, Citation
from radar_cmf.evaluation.retrieval_eval import citation_exact_match, recall_at_k
from radar_cmf.models import ScoredChunk


def chunk(norma_id: str, label: str) -> ScoredChunk:
    return ScoredChunk(chunk_id=f"{norma_id}{label}", norma_id=norma_id, section_label=label, text="t", score=1.0)


EXPECTED = [Citation(norma_id="ncg_502_2024", section_label="Artículo 3")]


def test_recall_norma_vs_seccion():
    retrieved = [chunk("ncg_502_2024", "Artículo 1"), chunk("ncg_1_2020", "Artículo 3"), chunk("ncg_502_2024", "Artículo 3")]
    assert recall_at_k(retrieved, EXPECTED, 2, "norma") == 1.0
    assert recall_at_k(retrieved, EXPECTED, 2, "seccion") == 0.0
    assert recall_at_k(retrieved, EXPECTED, 3, "seccion") == 1.0


def test_recall_treats_parts_as_their_section():
    assert recall_at_k([chunk("ncg_502_2024", "Artículo 3 (parte 2)")], EXPECTED, 1, "seccion") == 1.0


def test_citation_exact_match_is_sensitive_to_section():
    ok = Answer(text="x", citations=[Citation(norma_id="ncg_502_2024", section_label="Artículo 3")])
    wrong = Answer(text="x", citations=[Citation(norma_id="ncg_502_2024", section_label="Artículo 4")])
    assert citation_exact_match(ok, EXPECTED) and not citation_exact_match(wrong, EXPECTED)
