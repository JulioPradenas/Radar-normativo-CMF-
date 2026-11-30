from datetime import date

from radar_cmf.models import NormaRecord


def novedades_from_records(
    records: list[NormaRecord],
    snapshot_date: date,
    desde: int,
    limit: int,
) -> tuple[date, list[NormaRecord]]:
    items = [record for record in records if record.tipo == "NCG" and record.fecha.year >= desde]
    items.sort(key=lambda record: (record.fecha, record.numero), reverse=True)
    return snapshot_date, items[:limit]
