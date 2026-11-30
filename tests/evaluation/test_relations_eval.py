import pytest

from radar_cmf.evaluation.relations_eval import discrepancies, evaluate_relations, truth_from_records
from radar_cmf.extraction.relations import ExtractedRelations
from radar_cmf.ingest.cmf_listing import parse_listing
from radar_cmf.models import NormaRef

TRUTH = {
    "ncg_582_2026": {"modifica": {"NCG-532"}, "deroga": set()},
    "ncg_571_2026": {"modifica": {"NCG-431", "NCG-352", "CIR-1816"}, "deroga": set()},
}
PREDS = {
    "ncg_582_2026": ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=532)], deroga=[]),
    "ncg_571_2026": ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=431), NormaRef(tipo="NCG", numero=999)], deroga=[]),
}


def metric(metrics, relation_type):
    return next(m for m in metrics if m.relation_type == relation_type)


def test_micro_metrics():
    modifica = metric(evaluate_relations(PREDS, TRUTH, excluded_ocr=set()), "modifica")
    assert modifica.precision == pytest.approx(2 / 3)
    assert modifica.recall == pytest.approx(2 / 4)
    assert modifica.n_docs == 2
    low, high = modifica.ci_f1
    assert 0 <= low <= modifica.f1 <= high <= 1


def test_ocr_docs_excluded_and_counted():
    modifica = metric(evaluate_relations(PREDS, TRUTH, excluded_ocr={"ncg_571_2026"}), "modifica")
    assert modifica.n_docs == 1
    assert modifica.n_excluded_ocr == 1
    assert modifica.recall == pytest.approx(1.0)


def test_missing_prediction_counts_as_all_false_negatives():
    modifica = metric(evaluate_relations({"ncg_582_2026": PREDS["ncg_582_2026"]}, TRUTH, excluded_ocr=set()), "modifica")
    assert modifica.recall == pytest.approx(1 / 4)


def test_discrepancies_kinds():
    frame = discrepancies(PREDS, TRUTH)
    kinds = {(row.key, row.kind) for row in frame.itertuples()}
    assert kinds == {("NCG-999", "falso_positivo"), ("NCG-352", "falso_negativo"), ("CIR-1816", "falso_negativo")}
    assert list(frame.columns) == ["norma_id", "relation_type", "key", "kind"]


def test_truth_from_records_uses_only_declarations_of_the_emitting_row():
    from pathlib import Path

    records = parse_listing((Path(__file__).parent.parent / "fixtures" / "cmf_ncg_listing_2026-11-27.html").read_text(encoding="utf-8"))
    truth = truth_from_records(records)
    assert truth["ncg_581_2026"]["modifica"] == {"NCG-426"}
    assert truth["ncg_581_2026"]["deroga"] == set()
