import numpy as np
import pandas as pd
from pydantic import BaseModel

from radar_cmf.config import RANDOM_SEED
from radar_cmf.extraction.relations import ExtractedRelations
from radar_cmf.models import NormaRecord, RelationType

RELATION_TYPES = ("modifica", "deroga")
BOOTSTRAP_RESAMPLES = 1000

Truth = dict[str, dict[str, set[str]]]


class RelationMetrics(BaseModel):
    relation_type: str
    precision: float
    recall: float
    f1: float
    ci_f1: tuple[float, float]
    n_docs: int
    n_excluded_ocr: int


def _key(target_id: str) -> str:
    prefix, number, _ = target_id.split("_")
    return f"{prefix.upper()}-{number}"


def truth_from_records(records: list[NormaRecord]) -> Truth:
    """Relations declared in the emitting norma's own row ('modifica'/'deroga'), keyed as TIPO-NUMERO."""
    truth: Truth = {}
    for record in records:
        declared = {relation_type: set() for relation_type in RELATION_TYPES}
        for relation in record.relations:
            if relation.relation_type in (RelationType.MODIFICA, RelationType.DEROGA):
                declared[relation.relation_type.value].add(_key(relation.target_id))
        truth[record.norma_id] = declared
    return truth


def _predicted(prediction: ExtractedRelations | None, relation_type: str) -> set[str]:
    return {ref.key for ref in getattr(prediction, relation_type)} if prediction else set()


def _counts(norma_ids: list[str], predictions: dict[str, ExtractedRelations], truth: Truth, relation_type: str) -> np.ndarray:
    """Rows of (true positives, false positives, false negatives) per norma; a missing prediction is all false negatives."""
    rows = []
    for norma_id in norma_ids:
        expected = truth[norma_id][relation_type]
        found = _predicted(predictions.get(norma_id), relation_type)
        rows.append((len(expected & found), len(found - expected), len(expected - found)))
    return np.array(rows).reshape(-1, 3)


def _scores(counts: np.ndarray) -> tuple[float, float, float]:
    tp, fp, fn = counts.sum(axis=0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return float(precision), float(recall), float(f1)


def evaluate_relations(predictions: dict[str, ExtractedRelations], truth: Truth, excluded_ocr: set[str]) -> list[RelationMetrics]:
    norma_ids = [norma_id for norma_id in truth if norma_id not in excluded_ocr]
    rng = np.random.default_rng(RANDOM_SEED)
    metrics = []
    for relation_type in RELATION_TYPES:
        counts = _counts(norma_ids, predictions, truth, relation_type)
        precision, recall, f1 = _scores(counts)
        resampled = (
            [_scores(counts[rng.integers(0, len(counts), len(counts))])[2] for _ in range(BOOTSTRAP_RESAMPLES)] if len(counts) else [0.0]
        )
        metrics.append(
            RelationMetrics(
                relation_type=relation_type,
                precision=precision,
                recall=recall,
                f1=f1,
                ci_f1=(float(np.percentile(resampled, 2.5)), float(np.percentile(resampled, 97.5))),
                n_docs=len(norma_ids),
                n_excluded_ocr=len(excluded_ocr & set(truth)),
            )
        )
    return metrics


def discrepancies(predictions: dict[str, ExtractedRelations], truth: Truth) -> pd.DataFrame:
    rows = []
    for norma_id, declared in truth.items():
        for relation_type in RELATION_TYPES:
            found = _predicted(predictions.get(norma_id), relation_type)
            rows += [(norma_id, relation_type, key, "falso_positivo") for key in sorted(found - declared[relation_type])]
            rows += [(norma_id, relation_type, key, "falso_negativo") for key in sorted(declared[relation_type] - found)]
    return pd.DataFrame(rows, columns=["norma_id", "relation_type", "key", "kind"])
