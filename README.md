# Radar normativo CMF

Portafolio de muestra: ingesta de las Normas de Carácter General (NCG) de la CMF, grafo de normas que se modifican o derogan, cálculo de vigencia, y un agente que responde con citas validadas. Corre 100 % gratis (BigQuery Sandbox, Gemini free tier) y con un corpus deliberadamente pequeño.

## Arquitectura

```mermaid
flowchart LR
    A[Tabla NCG CMF] --> B[Snapshot + PDFs]
    L[LeyChile: Ley 21.521] --> C
    B --> C[Chunks por artículo/sección]
    C --> D[(BigQuery bronze)]
    D --> E[dbt: grafo y vigencia]
    C --> F[Embeddings Gemini]
    F --> G[VECTOR_SEARCH]
    C --> H[BM25 español]
    G --> I[Fusión RRF]
    H --> I
    E --> J[Agente LangGraph]
    I --> J
    J --> K[Respuesta con citas validadas]
```

Orquestación con Dagster (`orchestration/definitions.py`): ingest diario 07:00 (`cmf_listing_snapshot → … → bm25_index`) y alertas semanales los lunes 08:00 (America/Santiago).

## Cómo correrlo

```bash
uv sync
cp .env.example .env            # GEMINI_API_KEY
uv run radar ingest             # snapshot de la tabla + PDFs desde 2026
uv run radar load               # bronze a BigQuery
dbt build --project-dir dbt/radar_cmf --profiles-dir dbt/radar_cmf
uv run radar embed              # embeddings (caché reanudable)
uv run radar preguntar "¿Qué normas modificó la NCG 571?"
uv run radar servir                 # API local (preguntar, novedades, alertas, cadencia, consolidado)
uv run radar alertas                # diff de snapshots → reports/alerta_YYYY-MM-DD.md
uv run radar cadencia               # NCG por año y mes pico → reports/cadencia.md
uv run radar consolidado --norma-id ley_21521 --articulo "Artículo 19"
uv run radar extract obligaciones --norma-id ley_21521   # 1 llamada Gemini; caché reanudable
uv run radar eval obligaciones && uv run radar eval relaciones && uv run radar eval all
```

## Demo web

App de una página con datos sintéticos (corredora ficticia, permisos por rol, alertas de impacto y bitácora), desplegable gratis en Render: ver [`docs/demo.md`](docs/demo.md).

## Resultados

Copiados de [`reports/eval_report.md`](reports/eval_report.md) (27 preguntas; IC 95 % bootstrap).

| Evaluación | Resultado |
|---|---|
| Relaciones extraídas por LLM vs columnas CMF, `modifica` | F1 0,65 [0,42–0,95], n=26 NCG |
| Relaciones extraídas por LLM vs columnas CMF, `deroga` | F1 0,52 [0,18–1,00], n=26 NCG |
| recall@1 sección: bm25 / vector / híbrido | 0,77 / 0,85 / 1,00 |
| recall@3 sección (los tres modos) | 1,00 |
| Accuracy del router / exact match de citas | 1,00 / 1,00 |
| Juez LLM: faithfulness / answer_relevancy / context_precision | 1,00 / 0,97 / 0,44 |
| Obligaciones vs golden Ley 21.521 (n=6 secciones) | F1 0,33 [0,00–0,73], 11 predichas; la ventana de 12 k no cubre los artículos 7, 19 y 20 |

Lectura honesta: el recall perfecto desde k=3 refleja un golden set chico y escrito mirando el texto indexado, no una garantía general. La señal útil es que el híbrido gana en k=1. El `context_precision` bajo indica que al contexto entran fragmentos poco útiles (con `top_k=6`).

## Hallazgos de la fuente

- La tabla CMF declara las relaciones de forma asimétrica: de 794 aristas únicas, solo 512 aparecen en ambas normas; 279 solo en la emisora y 3 solo en la afectada.
- 71 de 583 normas tienen una vigencia que contradice las derogaciones del propio grafo (`mart_vigencia.inconsistente`).
- NCG por año (2019–2026): 6, 17, 12, 28, 10, 29, 28, 26. Mes pico en el snapshot: **abril 2022, 8 NCG** (el gancho de «6 en un mes» queda corto). `uv run radar cadencia`.
- Discrepancias del LLM: tablas de referencia dentro del texto generan falsos positivos y los documentos largos (NCG 571, 98 páginas) se leen solo parcialmente. Detalle en `reports/relaciones_discrepancias.csv` y `docs/decisiones.md`.

## Costo

0 USD: BigQuery Sandbox (tablas con expiración de 60 días), Gemini free tier, OCR local con Tesseract y CI de GitHub Actions sin credenciales.

## Fuera de alcance

Contenido de NCG anteriores a 2026 (el grafo y la vigencia sí las cubren), el DL 3.538, OCR masivo, reranking, evaluación con experto legal y consolidación jurídica artículo a artículo. `radar consolidado` solo pega los chunks `(parte n)` de una misma sección. La API corre en local (`radar servir`), no en Cloud Run. Alertas y cadencia son Markdown local, sin email ni Streamlit.

## Aviso legal

Esta respuesta no constituye asesoría legal. Las decisiones de diseño están en `docs/decisiones.md`.
