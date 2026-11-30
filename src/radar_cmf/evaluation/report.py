from pathlib import Path

import pandas as pd

from radar_cmf.evaluation.obligations_eval import ObligationMetrics
from radar_cmf.evaluation.relations_eval import RelationMetrics


def fmt(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def fmt_ci(mean: float, low: float, high: float) -> str:
    return f"{fmt(mean)} [{fmt(low)}–{fmt(high)}]"


def write_report(
    path: Path,
    relations: list[RelationMetrics],
    retrieval: pd.DataFrame,
    judge: pd.DataFrame,
    router_accuracy: float,
    citation_match: float,
    obligaciones: ObligationMetrics | None = None,
) -> None:
    lines = ["# Reporte de evaluación", "", "## Relaciones", ""]
    lines += ["| Relación | Precisión | Recall | F1 [IC 95 %] | Normas | Excluidas por OCR |", "|---|---|---|---|---|---|"]
    lines += [
        f"| {m.relation_type} | {fmt(m.precision)} | {fmt(m.recall)} | {fmt_ci(m.f1, *m.ci_f1)} | {m.n_docs} | {m.n_excluded_ocr} |"
        for m in relations
    ]
    if obligaciones is not None:
        lines += ["", "## Obligaciones", ""]
        lines += ["| Precisión | Recall | F1 [IC 95 %] | Golden | Predichas |", "|---|---|---|---|---|"]
        row = (
            f"| {fmt(obligaciones.precision)} | {fmt(obligaciones.recall)} | "
            f"{fmt_ci(obligaciones.f1, *obligaciones.ci_f1)} | {obligaciones.n_golden} | {obligaciones.n_predicted} |"
        )
        lines += [row]
    lines += ["", "## Retrieval", "", "Recall@k sobre preguntas de contenido, por modo y nivel.", ""]
    table = retrieval.pivot_table(index=["level", "mode"], columns="k", values="recall")
    lines += ["| Nivel | Modo | " + " | ".join(f"@{k}" for k in table.columns) + " |", "|---|---|" + "---|" * len(table.columns)]
    lines += [f"| {level} | {mode} | " + " | ".join(fmt(v) for v in row) + " |" for (level, mode), row in table.iterrows()]
    lines += ["", f"- Accuracy del router: {fmt(router_accuracy)}", f"- Exact match de citas (todas las preguntas): {fmt(citation_match)}"]
    lines += [
        "",
        "## RAGAS",
        "",
        "Juez LLM con definiciones de RAGAS (una llamada por pregunta, sin la librería); IC 95 % bootstrap sobre preguntas.",
        "",
    ]
    lines += ["| Métrica | Media [IC 95 %] | Preguntas |", "|---|---|---|"]
    lines += [f"| {r.metric} | {fmt_ci(r['mean'], r.ci_low, r.ci_high)} | {r.n} |" for _, r in judge.iterrows()]
    lines += [
        "",
        "## Limitaciones",
        "",
        "- Golden set pequeño (muestra de portafolio) y sin revisión de un experto legal.",
        "- Las preguntas de contenido las redactó el asistente a partir del texto indexado, lo que favorece al retrieval léxico.",
        "- Los IC son anchos por el tamaño de muestra; los modelos juez y generador son el mismo (Gemini), lo que sesga el juicio al alza.",
        "- Corpus: NCG 2026 con texto y Ley 21.521; normas escaneadas sin OCR quedan fuera.",
        "- Obligaciones: una llamada por norma; artículos > 8.000 caracteres se omiten (p. ej. art. 32).",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
