import pytest
from fastapi.testclient import TestClient

from radar_cmf.demo.engine import Engine, ExtractiveLlm
from radar_cmf.demo.evaluation import evaluate
from radar_cmf.demo.knowledge_base import KnowledgeBase, parse_document


@pytest.fixture
def engine() -> Engine:
    return Engine(KnowledgeBase(embed_fn=None), llm=None)


def test_corpus_loads_norms_docs_and_staged_norm(engine):
    kb = engine.kb
    assert {"ncg_901", "pr_ops_03", "act_dir_2026_11"} <= set(kb.docs)
    assert set(kb.staged) == {"ncg_906"}
    assert all(c.text.startswith(kb.docs[c.norma_id].titulo) for c in kb.chunks)


def test_role_filter_hides_restricted_documents(engine):
    question = "¿Cuánto presupuesto se aprobó para el proyecto de inteligencia artificial?"
    gerencia = engine.ask(question, "gerencia")
    comercial = engine.ask(question, "comercial")
    assert "act_dir_2026_11" in {c["doc_id"] for c in gerencia["citas"]}
    assert "act_dir_2026_11" not in {c["doc_id"] for c in comercial["citas"]}
    assert comercial["bloqueados"] >= 1


def test_derogated_norm_answers_from_graph(engine):
    result = engine.ask("¿Qué exige la NCG 903 sobre capacitación?", "operaciones")
    assert "No Vigente" in result["texto"] and "ncg_905" in result["texto"]


def test_publishing_norm_updates_graph_and_flags_dependent_procedure(engine):
    alerta = engine.kb.publicar("ncg_906")
    assert [d["doc_id"] for d in alerta.impactados] == ["pr_ops_03"]
    assert "ncg_906" in engine.ask("¿Qué normas modifican la NCG 901?", "operaciones")["texto"]
    result = engine.ask("¿En qué plazo debo responder un reclamo?", "operaciones")
    assert any("NCG 906" in a for a in result["advertencias"])


def test_extractive_llm_cites_evidence_verbatim():
    prompt = (
        "Evidencia:\n[norma_id=pr_ops_03 | section_label=2. Plazo]\nTítulo · 2. Plazo\nSe responde en 20 días hábiles. Otra frase."
        "\n\n[norma_id=x | section_label=y]\nT · y\nZ."
    )
    from radar_cmf.agent.citations import Answer

    answer = ExtractiveLlm().generate_json(prompt, Answer)
    assert answer.citations[0].norma_id == "pr_ops_03"
    assert answer.text.startswith("Se responde en 20 días hábiles.")


def test_bm25_eval_finds_expected_documents(engine):
    rows = evaluate(engine)["filas"]
    assert rows[0]["modo"] == "bm25" and rows[0]["recall@3"] >= 0.9


def test_parse_document_requires_frontmatter():
    with pytest.raises(ValueError):
        parse_document("sin encabezado")


def test_api_end_to_end(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from radar_cmf.demo import app as demo_app

    with TestClient(demo_app.app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert "Pehuén" in client.get("/").text
        body = client.post("/api/preguntar", json={"pregunta": "¿Puedo aceptar un regalo de una compañía?", "rol": "comercial"}).json()
        assert body["citas"] and body["citas"][0]["doc_id"] == "pol_cum_08"
        nuevo = client.post(
            "/api/documentos",
            json={
                "titulo": "Circular interna 12",
                "texto": "## Teletrabajo\nLos viernes se trabaja remoto desde la casa.",
                "roles": ["todos"],
            },
        ).json()
        assert nuevo["secciones"] == 1
        assert (
            client.post("/api/preguntar", json={"pregunta": "¿Qué día se trabaja remoto?", "rol": "operaciones"}).json()["citas"][0][
                "doc_id"
            ]
            == nuevo["doc_id"]
        )
        assert client.post("/api/radar/publicar/ncg_906").status_code == 200
        assert client.post("/api/radar/publicar/ncg_906").status_code == 404
        assert client.get("/api/calidad").json()["consultas"]
        client.post("/api/reiniciar")
