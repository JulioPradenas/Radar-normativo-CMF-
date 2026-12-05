"""Recall@k a nivel documento sobre el golden del demo, por modo de búsqueda (bm25 / vector / híbrido)."""

from pathlib import Path

import yaml

from radar_cmf.demo.engine import Engine

GOLDEN = Path(__file__).parent / "golden.yaml"
KS = (1, 3)


def evaluate(engine: Engine) -> dict:
    golden = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    modes = ["bm25", "vector", "hybrid"] if engine.kb.vector_ready else ["bm25"]
    rows = []
    for mode in modes:
        hits = dict.fromkeys(KS, 0)
        for item in golden:
            retriever, _ = engine.retriever(None, mode)
            docs = [c.norma_id for c in retriever.search(item["pregunta"], max(KS))]
            for k in KS:
                hits[k] += any(d in item["esperado"] for d in docs[:k])
        rows.append({"modo": mode, **{f"recall@{k}": round(hits[k] / len(golden), 2) for k in KS}})
    return {"preguntas": len(golden), "filas": rows}
