from datetime import date
from pathlib import Path

import pandas as pd
from typer.testing import CliRunner

from radar_cmf import cli
from radar_cmf.ingest.pdf_downloader import DownloadResult

FIXTURE = Path(__file__).parent / "fixtures" / "cmf_ncg_listing_2026-11-27.html"
runner = CliRunner()


def test_ingest_limits_downloads_and_writes_snapshot(tmp_path, monkeypatch):
    requested: list[str] = []

    def fake_download(records, dest_dir, **kwargs):
        requested.extend(r.norma_id for r in records)
        return [DownloadResult(norma_id=r.norma_id, path=dest_dir / f"{r.norma_id}.pdf", sha256="x", status="downloaded") for r in records]

    monkeypatch.setattr(cli, "fetch_listing", lambda *a, **k: FIXTURE.read_text(encoding="utf-8"))
    monkeypatch.setattr(cli, "download_pdfs", fake_download)
    monkeypatch.setattr(cli, "today", lambda: date(2026, 11, 28))

    result = runner.invoke(cli.app, ["ingest", "--limit", "5", "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert requested == ["ncg_583_2026", "ncg_582_2026", "ncg_581_2026", "ncg_580_2026", "ncg_579_2026"]
    snapshot = pd.read_parquet(tmp_path / "snapshots" / "normas_2026-11-28.parquet")
    assert len(snapshot) == 583
    assert {"norma_id", "numero", "fecha", "vigente_fuente", "relations_json"} <= set(snapshot.columns)
    assert (tmp_path / "snapshots" / "ncg_listing_2026-11-28.html").exists()
    assert "5 descargadas" in result.output


def test_ingest_skips_pdfs_before_since_year_but_keeps_full_snapshot(tmp_path, monkeypatch):
    requested: list[str] = []

    def fake_download(records, dest_dir, **kwargs):
        requested.extend(r.norma_id for r in records)
        return []

    monkeypatch.setattr(cli, "fetch_listing", lambda *a, **k: FIXTURE.read_text(encoding="utf-8"))
    monkeypatch.setattr(cli, "download_pdfs", fake_download)
    monkeypatch.setattr(cli, "today", lambda: date(2026, 11, 28))

    result = runner.invoke(cli.app, ["ingest", "--since-year", "2024", "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert requested
    assert all(int(norma_id.rsplit("_", 1)[1]) >= 2024 for norma_id in requested)
    assert len(pd.read_parquet(tmp_path / "snapshots" / "normas_2026-11-28.parquet")) == 583


def test_load_builds_three_tables_from_latest_snapshot(tmp_path, monkeypatch):
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    (snapshots / "ncg_listing_2026-11-28.html").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    loaded: dict[str, pd.DataFrame] = {}
    monkeypatch.setattr(cli, "load_dataframe", lambda frame, table, client=None: loaded.setdefault(table, frame) is frame and len(frame))
    monkeypatch.setattr(
        cli, "fetch_ley_xml", lambda id_norma: (Path(__file__).parent / "fixtures" / "leychile_21521.xml").read_text(encoding="utf-8")
    )

    result = runner.invoke(cli.app, ["load", "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert set(loaded) == {"raw_normas", "raw_relaciones", "raw_chunks", "raw_obligaciones"}
    assert list(loaded["raw_obligaciones"].columns) == ["obligacion_id", "norma_id", "section_label", "sujeto", "deber", "plazo"]
    assert len(loaded["raw_normas"]) == 583
    assert {"ley_21521"} <= set(loaded["raw_chunks"]["norma_id"])
    assert (tmp_path / "leyes" / "ley_21521.xml").exists()


def test_embed_caches_and_loads_raw_embeddings(tmp_path, monkeypatch):
    from radar_cmf.embed.embedder import FakeEmbedder

    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    (snapshots / "ncg_listing_2026-11-28.html").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    loaded: dict[str, pd.DataFrame] = {}
    monkeypatch.setattr(cli, "load_dataframe", lambda frame, table, client=None: loaded.setdefault(table, frame) is frame and len(frame))
    monkeypatch.setattr(
        cli, "fetch_ley_xml", lambda id_norma: (Path(__file__).parent / "fixtures" / "leychile_21521.xml").read_text(encoding="utf-8")
    )
    monkeypatch.setattr(cli, "GeminiEmbedder", FakeEmbedder)

    result = runner.invoke(cli.app, ["embed", "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert set(loaded) == {"raw_embeddings"}
    assert list(loaded["raw_embeddings"].columns) == ["chunk_id", "text_sha256", "embedding"]
    assert list((tmp_path / "cache").glob("embeddings_*.parquet"))


def test_eval_relaciones_writes_report_and_caches_predictions(tmp_path, monkeypatch, text_pdf):
    import json
    import shutil

    from radar_cmf.extraction.relations import ExtractedRelations
    from radar_cmf.llm.client import FakeLlm
    from radar_cmf.models import NormaRef

    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    (snapshots / "ncg_listing_2026-11-28.html").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "pdfs").mkdir()
    shutil.copy(text_pdf, tmp_path / "pdfs" / "ncg_581_2026.pdf")
    llm = FakeLlm([ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=426)], deroga=[])])
    monkeypatch.setattr(cli, "GeminiClient", lambda: llm)
    reports = tmp_path / "reports"

    result = runner.invoke(cli.app, ["eval", "relaciones", "--desde", "2026", "--data-dir", str(tmp_path), "--reports-dir", str(reports)])

    assert result.exit_code == 0, result.output
    metrics = json.loads((reports / "relaciones_eval.json").read_text())
    assert {m["relation_type"] for m in metrics} == {"modifica", "deroga"}
    assert metrics[0]["n_docs"] == 1
    assert (tmp_path / "cache" / "relaciones" / "ncg_581_2026.json").exists()
    assert (reports / "relaciones_discrepancias.csv").exists()
    runner.invoke(cli.app, ["eval", "relaciones", "--desde", "2026", "--data-dir", str(tmp_path), "--reports-dir", str(reports)])
    assert len(llm.prompts) == 1


def test_alertas_writes_markdown_from_single_snapshot(tmp_path):
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    (snapshots / "ncg_listing_2026-11-28.html").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    reports = tmp_path / "reports"
    result = runner.invoke(cli.app, ["alertas", "--data-dir", str(tmp_path), "--reports-dir", str(reports)])
    assert result.exit_code == 0, result.output
    text = (reports / "alerta_2026-11-28.md").read_text(encoding="utf-8")
    assert "## Normas nuevas" in text
    assert "dejaron de vigir" in result.output


def test_cadencia_writes_markdown_from_snapshot(tmp_path):
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    (snapshots / "ncg_listing_2026-11-28.html").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    reports = tmp_path / "reports"
    result = runner.invoke(cli.app, ["cadencia", "--data-dir", str(tmp_path), "--reports-dir", str(reports)])
    assert result.exit_code == 0, result.output
    text = (reports / "cadencia.md").read_text(encoding="utf-8")
    assert "| 2026 | 26 |" in text and "abril 2022" in text
    assert "583 NCG" in result.output


def test_consolidado_writes_ley_article(tmp_path):
    leyes = tmp_path / "leyes"
    leyes.mkdir()
    (leyes / "ley_21521.xml").write_text(
        (Path(__file__).parent / "fixtures" / "leychile_21521.xml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    reports = tmp_path / "reports"
    result = runner.invoke(
        cli.app,
        [
            "consolidado",
            "--norma-id",
            "ley_21521",
            "--articulo",
            "Artículo 19",
            "--data-dir",
            str(tmp_path),
            "--reports-dir",
            str(reports),
        ],
    )
    assert result.exit_code == 0, result.output
    text = (reports / "consolidado_ley_21521_Artículo_19.md").read_text(encoding="utf-8")
    assert "Artículo 19" in text and "seis meses" in text
    assert "1 artículo" in result.output


def test_extract_obligaciones_filters_norma_and_caches(tmp_path, monkeypatch):
    from radar_cmf.extraction.obligations import ExtractedObligaciones
    from radar_cmf.llm.client import FakeLlm
    from radar_cmf.models import Obligacion

    leyes = tmp_path / "leyes"
    leyes.mkdir()
    (leyes / "ley_21521.xml").write_text(
        (Path(__file__).parent / "fixtures" / "leychile_21521.xml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    predicted = ExtractedObligaciones(
        obligaciones=[
            Obligacion(norma_id="", section_label="Artículo 19", sujeto="La Comisión", deber="pronunciarse", plazo="seis meses")
        ]
    )
    llm = FakeLlm([predicted])
    monkeypatch.setattr(cli, "GeminiClient", lambda: llm)
    args = ["extract", "obligaciones", "--norma-id", "ley_21521", "--data-dir", str(tmp_path)]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    cache = tmp_path / "cache" / "obligaciones" / "ley_21521.json"
    assert cache.exists()
    assert len(llm.prompts) == 1
    runner.invoke(cli.app, args)
    assert len(llm.prompts) == 1
