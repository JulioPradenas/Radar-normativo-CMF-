from radar_cmf.agent.citations import DISCLAIMER, NO_EVIDENCE_MESSAGE, Answer, Citation, validate_citations, with_disclaimer
from radar_cmf.agent.graph_repo import GraphFact
from radar_cmf.models import ScoredChunk

CONTEXTS = [ScoredChunk(chunk_id="c1", norma_id="ncg_502_2024", section_label="Artículo 3", text="texto", score=1.0)]


def test_valid_citation_is_kept_and_invented_one_removed():
    answer = Answer(
        text="x",
        citations=[
            Citation(norma_id="ncg_502_2024", section_label="Artículo 3"),
            Citation(norma_id="ncg_1_2020", section_label="Artículo 9"),
        ],
    )
    assert validate_citations(answer, CONTEXTS, []).citations == [Citation(norma_id="ncg_502_2024", section_label="Artículo 3")]


def test_all_invalid_gives_no_evidence_message():
    answer = Answer(text="x", citations=[Citation(norma_id="ncg_1_2020", section_label="Artículo 9")])
    result = validate_citations(answer, CONTEXTS, [])
    assert result.text == NO_EVIDENCE_MESSAGE and result.citations == []


def test_graph_fact_citation_is_valid():
    fact = GraphFact(norma_id="ncg_494_2023", in_corpus=True)
    answer = Answer(text="x", citations=[Citation(norma_id="ncg_494_2023", section_label="Tabla de normativa CMF")])
    assert validate_citations(answer, [], [fact]).citations


def test_disclaimer_is_appended_once():
    assert with_disclaimer(with_disclaimer("hola")).endswith(DISCLAIMER)
    assert with_disclaimer(with_disclaimer("hola")).count(DISCLAIMER) == 1
