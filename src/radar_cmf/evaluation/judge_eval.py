import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from radar_cmf.config import RANDOM_SEED
from radar_cmf.llm.client import LlmClient

BOOTSTRAP_RESAMPLES = 1000
METRICS = ("faithfulness", "answer_relevancy", "context_precision")

JUDGE_PROMPT = """Eres un evaluador de respuestas de un sistema RAG sobre normativa financiera chilena. Devuelve tres puntajes entre 0 y 1.

- faithfulness: fracción de las afirmaciones de la respuesta que están respaldadas por los contextos.
- answer_relevancy: qué tan bien la respuesta aborda la pregunta (1 = la responde completa y directamente).
- context_precision: fracción de los contextos que son útiles para responder la pregunta.

Pregunta: {question}

Respuesta de referencia: {reference}

Respuesta evaluada: {answer}

Contextos:
{contexts}
"""


class JudgeScores(BaseModel):
    faithfulness: float = Field(ge=0, le=1)
    answer_relevancy: float = Field(ge=0, le=1)
    context_precision: float = Field(ge=0, le=1)


def bootstrap_ci(values: list[float]) -> tuple[float, float]:
    rng = np.random.default_rng(RANDOM_SEED)
    data = np.array(values)
    means = [rng.choice(data, size=len(data), replace=True).mean() for _ in range(BOOTSTRAP_RESAMPLES)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def run_judge(samples: list[dict], llm: LlmClient) -> pd.DataFrame:
    """LLM-as-judge with RAGAS-style definitions: one call per sample; mean and bootstrap 95% CI over questions."""
    scores = [
        llm.generate_json(
            JUDGE_PROMPT.format(
                question=s["question"],
                reference=s["reference"],
                answer=s["answer"],
                contexts="\n---\n".join(s["contexts"]),
            ),
            JudgeScores,
        )
        for s in samples
    ]
    rows = []
    for metric in METRICS:
        values = [getattr(score, metric) for score in scores]
        low, high = bootstrap_ci(values)
        rows.append({"metric": metric, "mean": float(np.mean(values)), "ci_low": low, "ci_high": high, "n": len(values)})
    return pd.DataFrame(rows)
