from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml
from pydantic import BaseModel

from radar_cmf.config import RANDOM_SEED
from radar_cmf.consolidado.join import base_section_label
from radar_cmf.models import Obligacion

BOOTSTRAP_RESAMPLES = 1000


class ObligationMetrics(BaseModel):
    precision: float
    recall: float
    f1: float
    ci_f1: tuple[float, float]
    n_golden: int
    n_predicted: int


def load_golden_obligaciones(path: Path) -> list[Obligacion]:
    return [Obligacion(**row) for row in yaml.safe_load(path.read_text(encoding="utf-8"))]


def _key(item: Obligacion) -> tuple[str, str]:
    return item.norma_id, base_section_label(item.section_label).casefold()


def _plazo(item: Obligacion) -> str | None:
    return None if item.plazo is None else item.plazo.casefold().strip()


def _match(predicted: Obligacion, golden: Obligacion) -> bool:
    if golden.plazo is None:
        return True
    got, wanted = _plazo(predicted), _plazo(golden)
    if got is None or wanted is None:
        return False
    return wanted == got or wanted in got


def evaluate_obligaciones(predicted: list[Obligacion], golden: list[Obligacion]) -> ObligationMetrics:
    gold_map = {_key(item): item for item in golden}
    pred_by_key: dict[tuple[str, str], list[Obligacion]] = defaultdict(list)
    for item in predicted:
        pred_by_key[_key(item)].append(item)
    counts = []
    for key, expected in gold_map.items():
        founds = pred_by_key.get(key, [])
        if not founds:
            counts.append((0, 0, 1))
        elif any(_match(found, expected) for found in founds):
            counts.append((1, 0, 0))
        else:
            counts.append((0, 1, 1))
    extra = sum(1 for key in pred_by_key if key not in gold_map)
    if extra:
        counts.append((0, extra, 0))
    matrix = np.array(counts, dtype=float).reshape(-1, 3) if counts else np.zeros((0, 3))
    tp, fp, fn = matrix.sum(axis=0) if len(matrix) else (0, 0, 0)
    precision = float(tp / (tp + fp)) if tp + fp else 0.0
    recall = float(tp / (tp + fn)) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    rng = np.random.default_rng(RANDOM_SEED)
    resampled = [_f1(matrix[rng.integers(0, len(matrix), len(matrix))]) for _ in range(BOOTSTRAP_RESAMPLES)] if len(matrix) else [0.0]
    return ObligationMetrics(
        precision=precision,
        recall=recall,
        f1=f1,
        ci_f1=(float(np.percentile(resampled, 2.5)), float(np.percentile(resampled, 97.5))),
        n_golden=len(golden),
        n_predicted=len(predicted),
    )


def _f1(counts: np.ndarray) -> float:
    tp, fp, fn = counts.sum(axis=0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return float(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
