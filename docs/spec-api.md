# API FastAPI `/preguntar` y `/novedades`

Misma semántica que el CLI. Sin Cloud Run (costo cero): `radar servir` en local.

- `POST /preguntar` `{pregunta}` → `{texto, citas, disclaimer}`. El texto termina con el disclaimer legal.
- `GET /novedades?desde=2026&limit=20` → NCG del último snapshot local, más recientes primero. Sin BigQuery.
- `GET /alertas` → digest del diff de snapshots (`nuevas`, `dejaron_de_vigir`, `relaciones_nuevas`, `markdown`).
- `GET /cadencia` → NCG por año, mes pico y markdown.
- `GET /consolidado?norma_id=&articulo=` → texto de la sección con las partes unidas.
- `GET /salud` → `{ok: true}`.
- Tests con agente y snapshot inyectados; no llama Gemini ni GCP.
