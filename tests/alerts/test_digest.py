from datetime import date

from radar_cmf.alerts.digest import AlertDigest, diff_snapshots, format_alert_markdown
from radar_cmf.models import NormaRecord, Relation, RelationType


def rec(norma_id: str, numero: int, fecha: date, vigente: bool = True, relations: list[Relation] | None = None) -> NormaRecord:
    return NormaRecord(
        norma_id=norma_id,
        tipo="NCG",
        numero=numero,
        fecha=fecha,
        titulo=f"NCG {numero}",
        pdf_url=None,
        vigente_fuente=vigente,
        relations=relations or [],
    )


def test_diff_detects_new_norma_vigencia_and_relation():
    old = [
        rec("ncg_1_2026", 1, date(2026, 1, 1), True),
        rec(
            "ncg_2_2026",
            2,
            date(2026, 2, 1),
            True,
            [Relation(source_id="ncg_2_2026", target_id="ncg_1_2026", relation_type=RelationType.MODIFICA, target_fecha=None)],
        ),
    ]
    new = [
        rec("ncg_1_2026", 1, date(2026, 1, 1), False),
        rec(
            "ncg_2_2026",
            2,
            date(2026, 2, 1),
            True,
            [
                Relation(source_id="ncg_2_2026", target_id="ncg_1_2026", relation_type=RelationType.MODIFICA, target_fecha=None),
                Relation(source_id="ncg_2_2026", target_id="ncg_1_2026", relation_type=RelationType.DEROGA, target_fecha=None),
            ],
        ),
        rec("ncg_3_2026", 3, date(2026, 3, 1), True),
    ]
    digest = diff_snapshots(old, new, date(2026, 11, 1), date(2026, 11, 8))
    assert [r.norma_id for r in digest.nuevas] == ["ncg_3_2026"]
    assert [r.norma_id for r in digest.dejaron_de_vigir] == ["ncg_1_2026"]
    assert [(r.source_id, r.relation_type) for r in digest.relaciones_nuevas] == [("ncg_2_2026", RelationType.DEROGA)]


def test_single_snapshot_uses_lookback_by_norma_date():
    records = [
        rec("ncg_old_2025", 1, date(2025, 1, 1)),
        rec("ncg_new_2026", 2, date(2026, 11, 5)),
    ]
    digest = diff_snapshots(None, records, date(2026, 11, 1), date(2026, 11, 8), lookback_days=7)
    assert [r.norma_id for r in digest.nuevas] == ["ncg_new_2026"]
    assert digest.dejaron_de_vigir == [] and digest.relaciones_nuevas == []


def test_markdown_lists_sections():
    digest = AlertDigest(
        from_date=date(2026, 11, 1),
        to_date=date(2026, 11, 8),
        nuevas=[rec("ncg_3_2026", 3, date(2026, 3, 1))],
        dejaron_de_vigir=[],
        relaciones_nuevas=[],
    )
    text = format_alert_markdown(digest)
    assert "ncg_3_2026" in text and "## Normas nuevas" in text
