import pandas as pd

from radar_cmf.evaluation.relations_eval import RelationMetrics
from radar_cmf.evaluation.report import write_report


def test_report_contains_sections(tmp_path):
    relations = [
        RelationMetrics(relation_type="modifica", precision=0.7, recall=0.6, f1=0.72, ci_f1=(0.65, 0.79), n_docs=26, n_excluded_ocr=0)
    ]
    retrieval = pd.DataFrame([{"mode": "hybrid", "level": "seccion", "k": 8, "recall": 0.8, "n": 13}])
    judge = pd.DataFrame([{"metric": "faithfulness", "mean": 0.9, "ci_low": 0.8, "ci_high": 1.0, "n": 13}])
    write_report(tmp_path / "r.md", relations, retrieval, judge, 1.0, 0.9)
    text = (tmp_path / "r.md").read_text()
    assert all(h in text for h in ("## Relaciones", "## Retrieval", "## RAGAS", "## Limitaciones"))
    assert "## Obligaciones" not in text
    assert "0,72 [0,65–0,79]" in text
