from datetime import date

from fastapi.testclient import TestClient

from radar_cmf.agent.citations import DISCLAIMER, Answer, Citation
from radar_cmf.alerts.digest import AlertDigest
from radar_cmf.api.app import create_app
from radar_cmf.cadencia.panel import CadenceReport, PeakMonth
from radar_cmf.consolidado.join import ConsolidatedArticle
from radar_cmf.models import NormaRecord


def record(norma_id: str, numero: int, fecha: date, vigente: bool = True) -> NormaRecord:
    return NormaRecord(
        norma_id=norma_id,
        tipo="NCG",
        numero=numero,
        fecha=fecha,
        titulo=f"NCG {numero}",
        pdf_url=f"https://example.test/{norma_id}.pdf",
        vigente_fuente=vigente,
        relations=[],
    )


def test_preguntar_returns_answer_and_disclaimer():
    def ask(pregunta: str) -> Answer:
        assert pregunta == "¿Qué modificó la NCG 571?"
        cita = Citation(norma_id="ncg_571_2026", section_label="Tabla de normativa CMF")
        return Answer(text=f"Modificó tres normas.\n\n{DISCLAIMER}", citations=[cita])

    def unused_novedades(**kwargs):
        raise AssertionError("not used")

    client = TestClient(create_app(ask=ask, list_novedades=unused_novedades))
    response = client.post("/preguntar", json={"pregunta": "¿Qué modificó la NCG 571?"})
    assert response.status_code == 200
    body = response.json()
    assert body["texto"].endswith(DISCLAIMER)
    assert body["disclaimer"] == DISCLAIMER
    assert body["citas"] == [{"norma_id": "ncg_571_2026", "section_label": "Tabla de normativa CMF"}]


def test_preguntar_rejects_empty_question():
    client = TestClient(create_app(ask=lambda q: Answer(text=q, citations=[]), list_novedades=lambda **k: (date.today(), [])))
    assert client.post("/preguntar", json={"pregunta": "  "}).status_code == 422


def test_novedades_filters_year_and_limits():
    snapshot = date(2026, 11, 28)
    records = [
        record("ncg_583_2026", 583, date(2026, 11, 20)),
        record("ncg_582_2026", 582, date(2026, 11, 10)),
        record("ncg_500_2023", 500, date(2023, 1, 1)),
    ]

    def list_novedades(desde: int, limit: int):
        items = [r for r in records if r.fecha.year >= desde]
        items.sort(key=lambda r: r.fecha, reverse=True)
        return snapshot, items[:limit]

    client = TestClient(create_app(ask=lambda q: Answer(text=q, citations=[]), list_novedades=list_novedades))
    body = client.get("/novedades", params={"desde": 2026, "limit": 1}).json()
    assert body["snapshot_date"] == "2026-11-28"
    assert [item["norma_id"] for item in body["items"]] == ["ncg_583_2026"]


def test_salud():
    client = TestClient(create_app(ask=lambda q: Answer(text=q, citations=[]), list_novedades=lambda **k: (date.today(), [])))
    assert client.get("/salud").json() == {"ok": True}


def test_alertas_returns_digest():
    digest = AlertDigest(
        from_date=date(2026, 11, 1),
        to_date=date(2026, 11, 8),
        nuevas=[record("ncg_3_2026", 3, date(2026, 3, 1))],
        dejaron_de_vigir=[],
        relaciones_nuevas=[],
    )
    client = TestClient(
        create_app(
            ask=lambda q: Answer(text=q, citations=[]),
            list_novedades=lambda **k: (date.today(), []),
            alertas=lambda: digest,
        )
    )
    body = client.get("/alertas").json()
    assert body["from_date"] == "2026-11-01"
    assert [item["norma_id"] for item in body["nuevas"]] == ["ncg_3_2026"]
    assert "## Normas nuevas" in body["markdown"]


def test_cadencia_returns_year_counts():
    report = CadenceReport(
        snapshot_date=date(2026, 11, 27),
        total=583,
        by_year={2022: 28, 2026: 26},
        peak=PeakMonth(year=2022, month=4, count=8),
        window_start=2019,
        window_mean=19.5,
    )
    client = TestClient(
        create_app(
            ask=lambda q: Answer(text=q, citations=[]),
            list_novedades=lambda **k: (date.today(), []),
            cadencia=lambda: report,
        )
    )
    body = client.get("/cadencia").json()
    assert body["total"] == 583
    assert body["by_year"]["2022"] == 28
    assert body["peak_year"] == 2022 and body["peak_month"] == 4 and body["peak_count"] == 8
    assert "abril 2022" in body["markdown"]


def test_consolidado_returns_stitched_article():
    item = ConsolidatedArticle(norma_id="ley_21521", section_label="Artículo 19", n_parts=3, text="seis meses")
    client = TestClient(
        create_app(
            ask=lambda q: Answer(text=q, citations=[]),
            list_novedades=lambda **k: (date.today(), []),
            consolidado=lambda **k: [item],
        )
    )
    body = client.get("/consolidado", params={"norma_id": "ley_21521", "articulo": "Artículo 19"}).json()
    assert body["items"][0]["n_parts"] == 3
    assert "seis meses" in body["markdown"]


def test_consolidado_404_when_empty():
    client = TestClient(
        create_app(
            ask=lambda q: Answer(text=q, citations=[]),
            list_novedades=lambda **k: (date.today(), []),
            consolidado=lambda **k: [],
        )
    )
    assert client.get("/consolidado", params={"norma_id": "ncg_1_2026"}).status_code == 404
