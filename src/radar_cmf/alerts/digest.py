from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel

from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.models import NormaRecord, Relation


class AlertDigest(BaseModel):
    from_date: date
    to_date: date
    nuevas: list[NormaRecord]
    dejaron_de_vigir: list[NormaRecord]
    relaciones_nuevas: list[Relation]


def _rel_key(relation: Relation) -> tuple[str, str, str]:
    return relation.source_id, relation.target_id, relation.relation_type.value


def _index(records: list[NormaRecord]) -> dict[str, NormaRecord]:
    return {record.norma_id: record for record in records}


def _relations(records: list[NormaRecord]) -> set[tuple[str, str, str]]:
    return {_rel_key(relation) for record in records for relation in record.relations}


def diff_snapshots(
    previous: list[NormaRecord] | None,
    current: list[NormaRecord],
    from_date: date,
    to_date: date,
    lookback_days: int = 7,
) -> AlertDigest:
    if previous is None:
        cutoff = to_date - timedelta(days=lookback_days)
        nuevas = [record for record in current if record.fecha >= cutoff]
        nuevas.sort(key=lambda record: record.fecha, reverse=True)
        return AlertDigest(from_date=from_date, to_date=to_date, nuevas=nuevas, dejaron_de_vigir=[], relaciones_nuevas=[])

    before, after = _index(previous), _index(current)
    nuevas = [after[nid] for nid in sorted(set(after) - set(before))]
    dejaron = [
        after[nid]
        for nid in sorted(set(before) & set(after))
        if before[nid].vigente_fuente and not after[nid].vigente_fuente
    ]
    old_rels, new_rels = _relations(previous), _relations(current)
    added = new_rels - old_rels
    relaciones = [relation for record in current for relation in record.relations if _rel_key(relation) in added]
    return AlertDigest(
        from_date=from_date,
        to_date=to_date,
        nuevas=nuevas,
        dejaron_de_vigir=dejaron,
        relaciones_nuevas=relaciones,
    )


def _snapshot_date(path: Path) -> date:
    return date.fromisoformat(path.stem.removeprefix("ncg_listing_"))


def load_alert_inputs(data_dir: Path) -> tuple[date, list[NormaRecord] | None, date, list[NormaRecord]]:
    paths = sorted((data_dir / "snapshots").glob("ncg_listing_*.html"))
    if not paths:
        raise FileNotFoundError("No hay snapshots en data/snapshots")
    latest = paths[-1]
    current = parse_listing(latest.read_text(encoding="utf-8"))
    to_date = _snapshot_date(latest)
    if len(paths) == 1:
        return to_date - timedelta(days=7), None, to_date, current
    previous_path = paths[-2]
    return _snapshot_date(previous_path), parse_listing(previous_path.read_text(encoding="utf-8")), to_date, current


def format_alert_markdown(digest: AlertDigest) -> str:
    lines = [
        f"# Alerta normativa {digest.from_date.isoformat()} → {digest.to_date.isoformat()}",
        "",
        f"{len(digest.nuevas)} normas nuevas, {len(digest.dejaron_de_vigir)} dejaron de vigir, "
        f"{len(digest.relaciones_nuevas)} relaciones nuevas.",
        "",
        "## Normas nuevas",
        "",
    ]
    lines += [f"- `{r.norma_id}` ({r.fecha.isoformat()}): {r.titulo}" for r in digest.nuevas] or ["- (ninguna)"]
    lines += ["", "## Dejaron de vigir", ""]
    lines += [f"- `{r.norma_id}`: {r.titulo}" for r in digest.dejaron_de_vigir] or ["- (ninguna)"]
    lines += ["", "## Relaciones nuevas", ""]
    lines += [f"- `{r.source_id}` {r.relation_type.value} `{r.target_id}`" for r in digest.relaciones_nuevas] or ["- (ninguna)"]
    return "\n".join(lines) + "\n"
