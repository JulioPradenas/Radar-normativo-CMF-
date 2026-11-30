# Decisiones

## Costo cero (28-nov-2026)

Julio fijó que el proyecto corre 100 % gratis, sin cuenta de facturación ni tarjeta. El proyecto GCP `keen-bazaar-495322-k5` tiene BigQuery API habilitada y facturación deshabilitada (BigQuery Sandbox).

| Plan original | Ahora | Por qué |
|---|---|---|
| Cloud Storage para PDFs (`sync_to_gcs`) | PDFs y snapshots en `data/` local | GCS exige facturación |
| Vertex AI (Gemini y embeddings) | Gemini API con clave de Google AI Studio (`GEMINI_API_KEY`) | Vertex exige facturación; AI Studio tiene capa gratuita sin tarjeta |
| Alerta de presupuesto USD 10 | Eliminada; se agrega espera entre requests y caché en disco | Sin facturación no hay gasto que alertar; el riesgo ahora son las cuotas gratuitas |
| Región `us-central1` | `US` | Ubicación estándar del Sandbox |
| dbt con cualquier materialización | Solo `table` y `view` | El Sandbox no admite DML (`MERGE`, incremental, snapshots) |
| Tablas permanentes | Expiran a los 60 días; `radar rebuild` las regenera desde `data/` | Límite del Sandbox; datasets con `default_table_expiration_ms` explícito |
| Carga por streaming / DML | Load jobs `WRITE_TRUNCATE` desde parquet local | El Sandbox no admite streaming inserts ni DML |
| `eval.yml` en GitHub Actions con Workload Identity Federation | Eliminado; evaluación solo local, reporte versionado | Cuotas gratuitas de Gemini y sin credenciales GCP en CI |

Riesgos abiertos (se resuelven al implementar, con ruling en el ledger):
- Límites vigentes de la capa gratuita de Gemini (modelo, RPM, RPD) para extracción de relaciones (~147 NCG desde 2020), embeddings y RAGAS.
- Que `VECTOR_SEARCH` sin índice funcione en el Sandbox (Task 6).
- La capa gratuita puede usar los datos enviados para mejorar productos de Google: aceptable, el corpus es normativa pública.
- El proyecto por defecto de `gcloud` en esta máquina es otro (`csa-obra-jp`): todo comando y cliente de este proyecto pasa el proyecto explícito.

## OCR (28-nov-2026, gate de la Task 3)

Muestreo de 20 NCG estratificadas por década (`reports/muestreo_ocr.csv`) más 10 de 2016-2020: **16 de 20 (80 %) sin capa de texto en la muestra estratificada**, muy sobre el umbral de 20 %. Escaneadas: todo hasta 2015; 5 de 6 entre 2016 y 2019; con texto: 2020 en adelante y 1 de 6 en 2016-2019. No hay año de corte limpio, y entre 2014 y 2019 hay ~70 NCG vigentes, así que descartarlas dejaba el corpus sin buena parte de la normativa en uso.

Ruling: OCR local con Tesseract 5 (gratis) en lugar de Document AI (exige facturación).
- `parse/ocr.py`: `ocr_pages` (pypdfium2 a 200 DPI + pytesseract `spa`, cache en `data/ocr/{norma_id}.json`) y `load_pages` (capa de texto si existe, OCR si no; PDF corrupto devuelve `([], False)`).
- Datos de idioma: `spa.traineddata` (tessdata_fast, 2,3 MB) en `data/tessdata/` (ignorado por git; se baja de `github.com/tesseract-ocr/tessdata_fast`). No se instaló nada en el sistema.
- Medido: ~1,3 s por página; la calidad sirve para RAG (ruido típico como `N*` por `N°`).
- Alcance: se hace OCR bajo demanda a las normas que el pipeline pida (vigentes sin capa de texto, y las que use la evaluación de relaciones); las no vigentes escaneadas quedan en el grafo sin chunks. En Task 5, `needs_ocr` en `raw_normas` significa "sin texto utilizable tras intentar OCR".
- Costo si es incorrecto: el OCR completo de todo el corpus escaneado serían horas de CPU local; el cache evita repetirlo.

## Alcance mínimo (28-nov-2026)

Julio fijó que es un portafolio de muestra: gratis y con el mínimo de CPU y tokens. Recorte:

- Contenido (chunks, embeddings, BM25, extracción de relaciones, golden set) solo para normas desde 2020 (ver recorte posterior a 2026 en "Embeddings"): 147 NCG (17 + 12 + 28 + 7 con PDF en 2023 + 29 + 28 + 26 por año), todas con capa de texto en la muestra, más Ley 21.521 y DL 3.538 de LeyChile. `config.CONTENT_FROM_YEAR = 2020`; `radar ingest --since-year` baja solo esos PDFs.
- El grafo y la vigencia siguen completos (583 normas): salen de la tabla CMF, no de los PDFs.
- OCR: el código queda (Task 3) pero solo se corre sobre 3 a 5 vigentes escaneadas (por ejemplo `ncg_218_2008`) para demostrar el soporte y medir cobertura. No es camino crítico.
- Evaluación de relaciones: `--desde 2020` (~147 normas) en lugar de `--desde 2015` (más de 300).
- Limitación a declarar en README y reporte: la búsqueda por contenido cubre desde 2020; las ~150 vigentes de 2008 a 2019 responden solo preguntas de grafo y vigencia.
- Costo si es incorrecto: preguntas de contenido sobre normas de 2008 a 2019 responden "no indexada"; ampliar el corte a 2016 suma ~30 normas y ~40 min de OCR.

## LeyChile (28-nov-2026, Task 4)

- `www.leychile.cl/Consulta/obtxml` ahora responde 401 (exige API-KEY). El mismo XML sigue disponible sin clave en `www.bcn.cl/leychile/consulta/obtxml?opt=7&idNorma=<id>`; `ingest/leychile.py` usa ese host.
- idNorma verificados: Ley 21.521 = 1187323 (55 artículos); DL 3.538 = 7168 (`CREA LA COMISIÓN PARA EL MERCADO FINANCIERO`, 145 chunks). El 7147 que parece el DL 3.538 es el DL 3.500 (pensiones).
- Los encabezados de artículo del chunker exigen puntuación o fin de línea tras el número, para que "el artículo 5 de la ley" al inicio de una línea de prosa no parta una sección.

## Carga bronze y dbt (28-nov-2026, Task 5)

Corrida real contra BigQuery Sandbox (`radar ingest` → `radar load` → `dbt build`): 0 errores, 13 pruebas OK y 2 warnings esperados.

- Bronze: `raw_normas` 583 filas, `raw_relaciones` 1.306, `raw_chunks` 4.155 (NCG desde 2020 más Ley 21.521 y DL 3.538). 147 PDFs descargados (121 nuevos).
- `mart_grafo_normas`: 794 aristas canónicas; 282 asimétricas (279 declaradas solo por la norma emisora, 3 solo por la afectada). La tabla de la CMF no refleja ambos lados de cada relación.
- `mart_vigencia`: 71 normas inconsistentes. 19 figuran vigentes en la fuente pero otra norma las deroga (las 19 esperadas); 52 figuran No Vigentes sin ninguna norma derogante en la tabla (derogadas por otra vía, por ejemplo una circular o un oficio, o dato faltante).
- 2 normas en alcance sin texto utilizable (`needs_ocr`): `ncg_544_2025` y `ncg_434_2020`. Se reportan como cobertura faltante; el OCR no se aplica por defecto (`radar load --ocr`).
- dbt corre con la instalación global (`dbt-core` 1.11 + `dbt-bigquery`, instalada con `uv tool`), perfil OAuth en `dbt/radar_cmf/profiles.yml` (`--profiles-dir dbt/radar_cmf`). No se agregó dbt como dependencia del proyecto para no sumar peso; se reevalúa en la Task 11 (Dagster y CI).

## Embeddings y recorte a 2026 (29-nov-2026, Task 6)

- La capa gratuita de `gemini-embedding-001` permite 1.000 requests por día y cada texto cuenta como una. Con 4.155 chunks (NCG desde 2020 más dos leyes) se agotó en la primera corrida (980 embeddings) y el resto habría tomado ~5 días. Se probó embeddings locales con `fastembed` y `paraphrase-multilingual-mpnet-base-v2`, pero en CPU tardaba demasiado y se descartó.
- Ruling: se reduce el corpus en vez de cambiar de modelo. `CONTENT_FROM_YEAR = 2026` (26 NCG, 941 chunks) más Ley 21.521 (127 chunks); el DL 3.538 queda fuera (idNorma 7168). Total 1.068 chunks. Los 941 de 2026 ya estaban en la caché, así que solo se llamó a Gemini para los 127 de la ley.
- Subir `CONTENT_FROM_YEAR` es solo cambiar la constante y repetir `radar ingest`, `radar load` y `radar embed` (la caché por hash evita recalcular); cada 1.000 chunks nuevos cuesta un día de cuota.
- Consecuencia a declarar: la búsqueda por contenido cubre solo NCG de 2026; el grafo y la vigencia cubren las 583 normas. La evaluación de relaciones (Task 8) usa las mismas 26 normas, así que sus intervalos serán anchos.
- `VECTOR_SEARCH` sin índice vectorial funciona en el Sandbox (fuerza bruta sobre 1.068 vectores de 768 dimensiones), con `score = 1 - distancia coseno`. Consulta de prueba sobre financiamiento colectivo devolvió fragmentos relevantes de `ncg_558_2026` y `ncg_559_2026` con scores ~0,74.

## Extracción de relaciones con Gemini vs tabla CMF (29-nov-2026, Task 8)

Corrida real `radar eval relaciones --desde 2026` sobre las 26 NCG de 2026 (0 excluidas por OCR), modelo `gemini-3.5-flash-lite`, solo las primeras 3 y últimas 2 páginas de cada PDF (máx. 12.000 caracteres). Verdad = relaciones `modifica`/`deroga` declaradas en la fila de la propia norma. IC 95 % por bootstrap sobre normas (1.000 remuestreos, semilla 42).

| Relación | Precisión | Recall | F1 [IC 95 %] |
|---|---|---|---|
| modifica | 0,53 | 0,86 | 0,65 [0,42-0,95] |
| deroga | 0,71 | 0,41 | 0,52 [0,18-1,00] |

Discrepancias (`reports/relaciones_discrepancias.csv`, 72 filas): modifica 16 falsos positivos y 3 falsos negativos; deroga 12 falsos positivos y 41 falsos negativos. Los intervalos son anchos porque n = 26 normas.

Clasificación parcial (dos normas revisadas a fondo, que concentran 66 de las 72 discrepancias; **no se revisaron 15 discrepancias sueltas como pedía el plan**):
- `ncg_581_2026` (5 páginas, 14 predichas, 13 falsos positivos): la norma modifica la NCG 426 y su texto reproduce una tabla de normas de referencia (NCG 499, 565, 571, circulares y oficios). El LLM las lista como modificadas. Clase: error del LLM por referencias de contexto (la tabla CMF solo declara NCG 426).
- `ncg_571_2026` (98 páginas, 41 falsos negativos de deroga y 3 de modifica): el LLM solo lee 5 de 98 páginas. Predice derogaciones de 14 NCG y la tabla CMF declara derogaciones de ~26 circulares. Clase: limitación de entrada (corte de páginas) y posible vacío o diferencia de criterio de la tabla CMF; no se verificó contra el texto completo.

Limitaciones a declarar en el README: n = 26, `gemini-3.5-flash` (los modelos `gemini-2.5-flash` ya no están disponibles para cuentas nuevas y `gemini-3.8-flash` y `3.7-flash` devolvían 503 saturado; `3.5-flash` colgaba más de 3 minutos por llamada, `3.5-flash-lite` responde en ~2 s) y la verdad de la tabla CMF no es un estándar de oro. Mejora posible si hubiera presupuesto: leer el PDF completo en normas largas.

## Texto consolidado por artículo (30-nov-2026)

Ruling: unir chunks `Artículo N (parte k)` quitando el overlap de 200 caracteres. No se aplica el grafo modifica/deroga al texto: la vigencia sigue a nivel de norma. CLI y `GET /consolidado`. Costo si incorrecto: el texto reconstruido puede diferir levemente del PDF si el chunker recortó espacios.

## Cadencia histórica (30-nov-2026)

Ruling: panel local (Markdown + `GET /cadencia`) desde el último snapshot HTML, no BigQuery ni Streamlit. Muestra NCG por año y el mes pico (en el fixture: abril 2022, 8 normas) para reemplazar el gancho «6 NCG en un mes». Costo si incorrecto: el recuento sigue a la `fecha` de la tabla CMF, no a la fecha de publicación en el Diario Oficial.

## Alertas semanales (30-nov-2026)

Ruling: digest por diff de los dos últimos HTML en `data/snapshots` (normas nuevas, vigente→no vigente, relaciones modifica/deroga nuevas). Un solo snapshot usa lookback de 7 días por `fecha` de la norma. Salida: `reports/alerta_*.md` y `GET /alertas`. Job Dagster `weekly_alerts` lunes 08:00 America/Santiago, excluido de `daily_ingest`. Sin email. Costo si incorrecto: el primer ingest no detecta cambios de vigencia, solo normas recientes.

## API FastAPI (30-nov-2026)

Ruling: FastAPI local (`radar servir`), sin Cloud Run. `/preguntar` reutiliza el mismo agente que el CLI; `/novedades` lee el snapshot en `data/`, no BigQuery; `/alertas` compara snapshots locales. Costo si incorrecto: hay que tener el corpus local para demo; no hay URL pública.

## Obligaciones y plazos (30-nov-2026)

Ruling: extraer obligaciones por `norma_id` (máx. 12.000 caracteres) desde artículos consolidados con deber/plazo, en orden del documento; omite artículos > 8.000 caracteres. Golden de 6 ítems de la Ley 21.521; matching `(norma_id, artículo sin "parte n")`. El plazo golden puede ser subcadena del extraído («dieciocho meses» ⊂ «plazo máximo de dieciocho meses…»); «seis meses» ≠ «6 meses». `radar extract obligaciones --norma-id ley_21521` es una sola llamada Gemini. El agente responde la ruta `obligaciones` desde esos hechos. Una norma CMF nombrada y no vigente sigue yendo al grafo. Leyes no están en `stg_normas`; “no está indexada” solo aplica a prefijos CMF (`ncg_`, `cir_`, `ofc_`, `ofo_`). Costo si incorrecto: el LLM puede extraer más deberes que el golden; “seis meses” vs “6 meses” cuenta como error. Se probó subir la ventana a 50.000 caracteres: la llamada se alarga, gasta más cuota y cambia las métricas; se revirtió para mantener el límite corto y el F1 0,33 ya publicado.

## Agente: respuesta de grafo sin LLM (30-nov-2026)

Ruling: la ruta grafo (y cualquier pregunta que nombre una norma no vigente o ausente) arma el texto desde `GraphFact`, sin llamar al LLM. El plan pedía que el LLM solo redactara a partir de hechos; en la revisión se vio que el modelo podía decir "Vigente" y el nodo igual pegaba la cita de la tabla CMF. Costo si es incorrecto: el tono es más rígido; no se pierde información de la tabla.

El job diario `daily_ingest` selecciona todos los assets y los modelos dbt dependen de `bronze_tables`, para que un "Modificada por" nuevo llegue a `mart_grafo_normas` el mismo día.

## Agente con citas validadas

- Router determinista (regex, sin LLM): ruta `grafo` si la pregunta nombra una norma y usa raíces modific/derog/vigen/reemplaz; el resto va a `contenido`.
- Ruta grafo: el LLM solo redacta a partir de hechos de `mart_grafo_normas` y `stg_normas`; las citas se fijan por código ("Tabla de normativa CMF"). Si la norma no está en el corpus, se responde sin llamar al LLM.
- Ruta contenido: las citas del LLM se validan contra los chunks recuperados; las inventadas se descartan y, si no queda ninguna, se responde con el mensaje de falta de respaldo. Toda respuesta termina con el disclaimer.
- Limitación: el estado "Vigente" proviene de la columna CMF (`vigente_fuente`), no de un cálculo propio.

## Evaluación de retrieval y juez

- Golden set de 27 preguntas (13 de contenido redactadas por el asistente a partir del texto indexado, 14 de grafo generadas de la tabla CMF con semilla fija), en vez de 50-80: es un portafolio y cada pregunta consume cuota de Gemini.
- Sin la librería RAGAS: un juez LLM (una llamada por pregunta) con las definiciones de faithfulness, answer_relevancy y context_precision; una sola corrida, IC bootstrap sobre preguntas. Evita una dependencia pesada y ~10x llamadas.
- Limitación: las preguntas de contenido se escribieron mirando el texto, por lo que el recall (1,00 desde k=3) está inflado; el juez y el generador son el mismo modelo.
