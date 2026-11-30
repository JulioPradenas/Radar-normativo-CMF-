import shutil
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSelection,
    Definitions,
    ScheduleDefinition,
    asset,
    define_asset_job,
)
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from radar_cmf import cli
from radar_cmf.config import DATA_DIR
from radar_cmf.load.content import build_corpus
from radar_cmf.retrieval.bm25_index import Bm25Index

ROOT = Path(__file__).parent.parent
dbt_project = DbtProject(project_dir=ROOT / "dbt" / "radar_cmf", profiles_dir=ROOT / "dbt" / "radar_cmf")
dbt_project.prepare_if_dev()


@asset
def cmf_listing_snapshot() -> None:
    cli.ingest(limit=0, since_year=cli.CONTENT_FROM_YEAR, data_dir=DATA_DIR)


@asset(deps=[cmf_listing_snapshot])
def pdf_files() -> None:
    cli.ingest(limit=None, since_year=cli.CONTENT_FROM_YEAR, data_dir=DATA_DIR)


@asset(deps=[pdf_files])
def chunks() -> int:
    _, records = cli._latest_snapshot(DATA_DIR)
    return len(build_corpus(records, DATA_DIR / "pdfs", cli._ley_xmls(DATA_DIR))[0])


@asset(deps=[chunks])
def bronze_tables() -> None:
    cli.load(ocr=False, data_dir=DATA_DIR)


@dbt_assets(manifest=dbt_project.manifest_path)
def radar_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


radar_dbt_assets = radar_dbt_assets.map_asset_specs(
    lambda spec: spec.replace_attributes(deps=[*spec.deps, AssetKey("bronze_tables")])
)


@asset(deps=[AssetKey("stg_chunks")])
def embeddings() -> None:
    cli.embed(data_dir=DATA_DIR)


@asset(deps=[embeddings, AssetKey("stg_chunks")])
def bm25_index() -> None:
    _, records = cli._latest_snapshot(DATA_DIR)
    chunks_ = build_corpus(records, DATA_DIR / "pdfs", cli._ley_xmls(DATA_DIR))[0]
    Bm25Index.build(chunks_).save(DATA_DIR / "bm25")


@asset
def weekly_alert_digest() -> None:
    cli.alertas(data_dir=DATA_DIR, reports_dir=ROOT / "reports")


daily_ingest = define_asset_job("daily_ingest", selection=AssetSelection.all() - AssetSelection.assets(weekly_alert_digest))
daily_ingest_schedule = ScheduleDefinition(job=daily_ingest, cron_schedule="0 7 * * *", execution_timezone="America/Santiago")
weekly_alerts = define_asset_job("weekly_alerts", selection=AssetSelection.assets(weekly_alert_digest))
weekly_alerts_schedule = ScheduleDefinition(job=weekly_alerts, cron_schedule="0 8 * * 1", execution_timezone="America/Santiago")

def _dbt_executable() -> Path:
    found = shutil.which("dbtf") or shutil.which("dbt")
    return Path(found) if found else ROOT / "orchestration" / "dbt_placeholder.sh"


defs = Definitions(
    assets=[
        cmf_listing_snapshot,
        pdf_files,
        chunks,
        bronze_tables,
        radar_dbt_assets,
        embeddings,
        bm25_index,
        weekly_alert_digest,
    ],
    jobs=[daily_ingest, weekly_alerts],
    schedules=[daily_ingest_schedule, weekly_alerts_schedule],
    resources={
        "dbt": DbtCliResource(
            project_dir=dbt_project,
            profiles_dir=str(ROOT / "dbt" / "radar_cmf"),
            dbt_executable=_dbt_executable(),
        )
    },
)
