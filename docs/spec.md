# Radar normativo CMF: spec del MVP

Fuente: página Notion "Radar normativo CMF con RAG evaluado y grafo de normas" (Búsqueda de empleo / Ideas de proyectos), revisión del 27-nov-2026.
URL: https://app.notion.com/p/42608db507c281c4bce7d1185603a0d2

## Problema

Los equipos de cumplimiento de fintechs y bancos necesitan saber qué norma CMF les aplica, qué obligación crea, qué plazo tiene y qué norma anterior modifica. El radar ingiere cada NCG, arma un grafo "modifica a / derogada por" a nivel de norma y responde preguntas citando el fragmento exacto.

## Alcance del MVP (semanas 1–6, ~10 h/sem)

1. Ingesta incremental de la tabla CMF de NCG y sus PDFs; XML de LeyChile para leyes base (Ley 21.521 Fintec, DL 3.538).
2. Muestreo de ~20 PDFs de distintos años para decidir OCR.
3. Modelo en BigQuery + dbt: normas, fragmentos, relaciones, grafo y vigencia **a nivel de norma**, con tests de integridad.
4. RAG híbrido (BM25 + embeddings + RRF; reranking solo si la evaluación muestra mejora) con citas.
5. Evaluación:
   - Relaciones extraídas por LLM desde el PDF vs columnas oficiales CMF (precision/recall/F1, sin etiquetado manual).
   - Retrieval determinista: recall@k, exact match de norma y fragmento citado.
   - Golden set de 50–80 preguntas con RAGAS (faithfulness, answer relevancy, context precision) reportado con intervalos.
6. Agente LangGraph mínimo: router, retrieval, respuesta con citas.

**Fuera del MVP (planes posteriores):** extracción de obligaciones y plazos (fase 2), endpoints FastAPI `/preguntar` y `/novedades`, alertas semanales, panel de cadencia histórica, texto consolidado por artículo.

## Decisiones fijadas en la revisión

- Vigencia a nivel de norma, no de artículo.
- BigQuery `VECTOR_SEARCH`, no Vertex AI Vector Search (cobra por hora de nodo). Alertas de presupuesto GCP desde el día 1.
- Scraping con headers de navegador, rate limiting y revisión de robots.txt/términos.
- LangGraph chico.
- Orquestador: Dagster (igual que el resto del portafolio). La propiedad Stack en Notion dice Prefect; se mantiene Dagster salvo que una oferta pida Prefect.
- Disclaimer visible: no constituye asesoría legal.
- El gancho "6 NCG en un mes" se reemplaza por cadencia histórica calculada con los datos.

## Hechos verificados de la fuente (27-nov-2026)

Página: `https://www.cmfchile.cl/institucional/legislacion_normativa/normativa2.php?tiponorma=NCG&hidden_mercado=%25`
Copia: `tests/fixtures/cmf_ncg_listing_2026-11-27.html`

- `curl` sin User-Agent de navegador recibe 403; con UA de Chrome responde 200 (~1 MB). `robots.txt` responde 403/página de error: no hay robots publicado.
- 583 filas de NCG (1981–2026), todas con 18 `<td>` en este orden:
  `0 tipo · 1 número (link PDF) · 2 fecha dd/mm/yyyy · 3 título · 4 texto refundido · 5 informe normativo · 6 resolución número · 7 resolución fecha · 8 resolución referencia · 9 modifica_a número · 10 modifica_a fecha · 11 modificada_por número · 12 fecha · 13 deroga_a número · 14 fecha · 15 derogada_por número · 16 fecha · 17 vigencia`
- PDF propio: `href='../../normativa/ncg_583_2026.pdf'` → `https://www.cmfchile.cl/normativa/ncg_583_2026.pdf`. El stem (`ncg_583_2026`) es el ID de norma. 3 filas no tienen PDF.
- Celdas de relación pueden traer varias referencias: cada una es `<a href='../../normativa/<stem>.pdf'>N</a>` seguido de un `<a href='https://www.cmfchile.cl/portal/...'>` vacío que se ignora. Las fechas de la columna par van separadas por saltos de línea.
- Prefijos referenciados: `ncg`, `cir`, `ofc`, `ofo`.
- Conteos: 299 NCG modifican otra; 156 tienen "Derogada por".
- Vigencia: celda vacía o `No<br>Vigente` (189). 137 No Vigente con derogada_por, 52 No Vigente sin derogada_por, **19 vigentes con derogada_por** (inconsistencia de la fuente).
- Casos de test: NCG 571 modifica a `ncg_431_2019`, `ncg_352_2013`, `cir_1816_2006`. NCG 582 modifica a `ncg_532_2025`. `ncg_494_2023` está No Vigente y derogada por `ncg_502_2024`.
