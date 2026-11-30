# Reporte de evaluación

## Relaciones

| Relación | Precisión | Recall | F1 [IC 95 %] | Normas | Excluidas por OCR |
|---|---|---|---|---|---|
| modifica | 0,53 | 0,86 | 0,65 [0,42–0,95] | 26 | 0 |
| deroga | 0,71 | 0,41 | 0,52 [0,18–1,00] | 26 | 0 |

## Obligaciones

| Precisión | Recall | F1 [IC 95 %] | Golden | Predichas |
|---|---|---|---|---|
| 0,33 | 1,00 | 0,50 [0,18–1,00] | 6 | 35 |

## Retrieval

Recall@k sobre preguntas de contenido, por modo y nivel.

| Nivel | Modo | @1 | @3 | @5 | @8 |
|---|---|---|---|---|---|
| norma | bm25 | 0,92 | 1,00 | 1,00 | 1,00 |
| norma | hybrid | 1,00 | 1,00 | 1,00 | 1,00 |
| norma | vector | 1,00 | 1,00 | 1,00 | 1,00 |
| seccion | bm25 | 0,77 | 1,00 | 1,00 | 1,00 |
| seccion | hybrid | 1,00 | 1,00 | 1,00 | 1,00 |
| seccion | vector | 0,85 | 1,00 | 1,00 | 1,00 |

- Accuracy del router: 1,00
- Exact match de citas (todas las preguntas): 1,00

## RAGAS

Juez LLM con definiciones de RAGAS (una llamada por pregunta, sin la librería); IC 95 % bootstrap sobre preguntas.

| Métrica | Media [IC 95 %] | Preguntas |
|---|---|---|
| faithfulness | 1,00 [1,00–1,00] | 13 |
| answer_relevancy | 0,97 [0,93–1,00] | 13 |
| context_precision | 0,44 [0,30–0,61] | 13 |

## Limitaciones

- Golden set pequeño (muestra de portafolio) y sin revisión de un experto legal.
- Las preguntas de contenido las redactó el asistente a partir del texto indexado, lo que favorece al retrieval léxico.
- Los IC son anchos por el tamaño de muestra; los modelos juez y generador son el mismo (Gemini), lo que sesga el juicio al alza.
- Corpus: NCG 2026 con texto y Ley 21.521; normas escaneadas sin OCR quedan fuera.
- Obligaciones: una llamada por norma; artículos > 8.000 caracteres se omiten (p. ej. art. 32).
