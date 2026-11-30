import importlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dagster import AssetKey

from orchestration.definitions import defs


def test_definitions_load():
    assert defs.get_job_def("daily_ingest") is not None


def test_definitions_load_without_dbt_on_path(monkeypatch):
    real_which = shutil.which

    def no_dbt(cmd, *args, **kwargs):
        name = Path(str(cmd)).name
        if name in {"dbt", "dbtf"}:
            return None
        return real_which(cmd, *args, **kwargs)

    monkeypatch.setattr(shutil, "which", no_dbt)
    import orchestration.definitions as mod

    importlib.reload(mod)
    assert mod.defs.get_job_def("daily_ingest") is not None


def test_asset_order():
    graph = defs.resolve_asset_graph()
    key = AssetKey("bm25_index")
    ancestors = graph.get_all_asset_keys()
    assert AssetKey("cmf_listing_snapshot") in graph.get(key).parent_keys or AssetKey("cmf_listing_snapshot") in _ancestors(graph, key)
    assert key in ancestors


def test_daily_job_rebuilds_graph_marts():
    graph = defs.resolve_asset_graph()
    mart = AssetKey("mart_grafo_normas")
    assert AssetKey("bronze_tables") in _ancestors(graph, mart)
    job_keys = defs.get_repository_def().get_job("daily_ingest").asset_layer.executable_asset_keys
    assert mart in job_keys


def _ancestors(graph, key):
    seen, stack = set(), list(graph.get(key).parent_keys)
    while stack:
        parent = stack.pop()
        if parent not in seen:
            seen.add(parent)
            stack.extend(graph.get(parent).parent_keys)
    return seen


def test_schedule_timezone():
    schedule = defs.get_schedule_def("daily_ingest_schedule")
    assert schedule.execution_timezone == "America/Santiago" and schedule.cron_schedule == "0 7 * * *"


def test_weekly_alerts_excluded_from_daily_ingest():
    assert defs.get_job_def("weekly_alerts") is not None
    weekly = AssetKey("weekly_alert_digest")
    daily_keys = defs.get_repository_def().get_job("daily_ingest").asset_layer.executable_asset_keys
    weekly_keys = defs.get_repository_def().get_job("weekly_alerts").asset_layer.executable_asset_keys
    assert weekly not in daily_keys
    assert weekly in weekly_keys
    schedule = defs.get_schedule_def("weekly_alerts_schedule")
    assert schedule.execution_timezone == "America/Santiago" and schedule.cron_schedule == "0 8 * * 1"
