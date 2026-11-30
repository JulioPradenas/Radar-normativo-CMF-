from pathlib import Path

import pytest

from radar_cmf.evaluation.obligations_eval import evaluate_obligaciones, load_golden_obligaciones
from radar_cmf.models import Obligacion

GOLDEN_PATH = Path("eval/golden_obligaciones.yaml")


def item(**kwargs) -> Obligacion:
    defaults = dict(
        norma_id="ley_21521",
        section_label="Artículo 19",
        sujeto="La Comisión",
        deber="pronunciarse",
        plazo="seis meses",
    )
    return Obligacion(**{**defaults, **kwargs})


def test_golden_file_has_at_least_six_items():
    golden = load_golden_obligaciones(GOLDEN_PATH)
    assert len(golden) >= 6
    assert {row.norma_id for row in golden} == {"ley_21521"}
    assert any(row.plazo == "seis meses" for row in golden)


def test_perfect_match_is_one():
    golden = [item(), item(section_label="Artículo 12", plazo=None, deber="políticas")]
    metrics = evaluate_obligaciones(golden, golden)
    assert metrics.precision == metrics.recall == metrics.f1 == 1.0
    assert metrics.n_golden == 2


def test_plazo_substring_matches_and_numeral_does_not():
    golden = [item(plazo="dieciocho meses")]
    verbose = [item(plazo="plazo máximo de dieciocho meses contado desde su publicación")]
    assert evaluate_obligaciones(verbose, golden).f1 == 1.0
    assert evaluate_obligaciones([item(plazo="6 meses")], [item()]).f1 == 0.0


def test_wrong_deadline_is_miss_and_false_positive():
    golden = [item()]
    predicted = [item(plazo="6 meses")]
    metrics = evaluate_obligaciones(predicted, golden)
    assert metrics.precision == 0.0
    assert metrics.recall == 0.0


def test_any_row_of_same_article_can_match_plazo():
    golden = [item()]
    predicted = [item(plazo=None, deber="comunicar"), item()]
    assert evaluate_obligaciones(predicted, golden).recall == 1.0


def test_parte_suffix_matches_canonical_article():
    golden = [item(section_label="Artículo 19")]
    predicted = [item(section_label="Artículo 19 (parte 2)")]
    assert evaluate_obligaciones(predicted, golden).f1 == 1.0


def test_extra_prediction_lowers_precision():
    golden = [item()]
    predicted = [item(), item(section_label="Artículo 99", plazo=None)]
    metrics = evaluate_obligaciones(predicted, golden)
    assert metrics.precision == pytest.approx(0.5)
    assert metrics.recall == 1.0
