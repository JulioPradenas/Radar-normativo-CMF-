from datetime import date

from radar_cmf.agent.citations import DISCLAIMER, NO_EVIDENCE_MESSAGE, Answer, Citation
from radar_cmf.agent.graph import build_agent
from radar_cmf.agent.graph_repo import InMemoryGraphRepo
from radar_cmf.agent.obligation_repo import InMemoryObligationRepo
from radar_cmf.llm.client import FakeLlm
from radar_cmf.models import NormaRecord, Obligacion, Relation, RelationType, ScoredChunk


def record(norma_id: str, numero: int, vigente: bool, relations: list[Relation] | None = None) -> NormaRecord:
    return NormaRecord(
        norma_id=norma_id,
        tipo="NCG",
        numero=numero,
        fecha=date(2024, 1, 1),
        titulo="t",
        pdf_url=None,
        vigente_fuente=vigente,
        relations=relations or [],
    )


REPO = InMemoryGraphRepo(
    [
        record("ncg_494_2023", 494, False),
        record(
            "ncg_502_2024",
            502,
            True,
            [Relation(source_id="ncg_502_2024", target_id="ncg_494_2023", relation_type=RelationType.DEROGA, target_fecha=None)],
        ),
    ]
)


class SpyRetriever:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self.chunks, self.calls = chunks, 0

    def search(self, query: str, top_k: int = 8) -> list[ScoredChunk]:
        self.calls += 1
        return self.chunks


def test_graph_route_reports_validity_and_deroga():
    llm = FakeLlm([Answer(text="La NCG 494 sigue Vigente.", citations=[])])
    retriever = SpyRetriever([])
    result = build_agent(retriever, llm, REPO).invoke({"question": "¿Está vigente la NCG 494?"})["answer"]
    assert "No Vigente" in result.text and "ncg_502_2024" in result.text
    assert result.citations == [Citation(norma_id="ncg_494_2023", section_label="Tabla de normativa CMF")]
    assert result.text.endswith(DISCLAIMER) and retriever.calls == 0 and llm.prompts == []


def test_content_question_naming_derogada_does_not_retrieve():
    llm = FakeLlm([Answer(text="Inventado desde otro documento.", citations=[])])
    retriever = SpyRetriever(
        [ScoredChunk(chunk_id="c1", norma_id="ncg_502_2024", section_label="Artículo 3", text="Deberán reportar.", score=1.0)]
    )
    result = build_agent(retriever, llm, REPO).invoke({"question": "¿Qué establece la NCG 494?"})["answer"]
    assert "No Vigente" in result.text and "ncg_502_2024" in result.text
    assert retriever.calls == 0 and llm.prompts == []
    assert result.text.endswith(DISCLAIMER)


def test_graph_route_unknown_norma_does_not_call_llm_or_retriever():
    llm, retriever = FakeLlm([]), SpyRetriever([])
    result = build_agent(retriever, llm, REPO).invoke({"question": "¿Qué modificó la NCG 9999?"})["answer"]
    assert "no está indexada" in result.text and result.text.endswith(DISCLAIMER)
    assert retriever.calls == 0 and llm.prompts == []


def test_content_route_keeps_valid_citation():
    chunk = ScoredChunk(chunk_id="c1", norma_id="ncg_502_2024", section_label="Artículo 3", text="Deberán reportar.", score=1.0)
    llm = FakeLlm([Answer(text="Deben reportar.", citations=[Citation(norma_id="ncg_502_2024", section_label="Artículo 3")])])
    retriever = SpyRetriever([chunk])
    result = build_agent(retriever, llm, REPO).invoke({"question": "¿Qué exige el artículo 3 de la NCG 502?"})["answer"]
    assert result.citations and retriever.calls == 1 and result.text.endswith(DISCLAIMER)


def test_content_route_with_invented_citation_gives_no_evidence():
    chunk = ScoredChunk(chunk_id="c1", norma_id="ncg_502_2024", section_label="Artículo 3", text="x", score=1.0)
    llm = FakeLlm([Answer(text="Inventado.", citations=[Citation(norma_id="ncg_1_2020", section_label="Artículo 1")])])
    result = build_agent(SpyRetriever([chunk]), llm, REPO).invoke({"question": "¿Qué debe reportar un proveedor?"})["answer"]
    assert result.text.startswith(NO_EVIDENCE_MESSAGE) and result.citations == []


def test_deadline_question_uses_obligaciones_not_retriever():
    llm, retriever = FakeLlm([]), SpyRetriever([])
    repo = InMemoryObligationRepo(
        [
            Obligacion(
                norma_id="ley_21521",
                section_label="Artículo 19 (parte 2)",
                sujeto="La Comisión",
                deber="pronunciarse sobre las solicitudes de inscripción",
                plazo="seis meses",
            )
        ]
    )
    result = build_agent(retriever, llm, REPO, repo).invoke(
        {"question": "¿En qué plazo debe pronunciarse la Comisión según la Ley 21.521?"}
    )["answer"]
    assert "seis meses" in result.text and "Artículo 19 (parte 2)" in result.text
    assert result.citations == [Citation(norma_id="ley_21521", section_label="Artículo 19 (parte 2)")]
    assert retriever.calls == 0 and llm.prompts == [] and result.text.endswith(DISCLAIMER)


def test_plazo_on_derogada_does_not_retrieve():
    llm, retriever = FakeLlm([]), SpyRetriever([])
    result = build_agent(retriever, llm, REPO).invoke({"question": "¿Qué plazo tiene la NCG 494?"})["answer"]
    assert "No Vigente" in result.text and retriever.calls == 0


def test_inmemory_repo_reads_inverse_declarations():
    repo = InMemoryGraphRepo(
        [
            record(
                "ncg_10_2024",
                10,
                True,
                [Relation(source_id="ncg_10_2024", target_id="ncg_20_2024", relation_type=RelationType.MODIFICADA_POR, target_fecha=None)],
            ),
            record("ncg_20_2024", 20, True),
        ]
    )
    from radar_cmf.models import NormaRef

    fact = repo.facts([NormaRef(tipo="NCG", numero=10)])[0]
    assert fact.modificada_por == ["ncg_20_2024"]
    assert repo.facts([NormaRef(tipo="NCG", numero=20)])[0].modifica == ["ncg_10_2024"]
