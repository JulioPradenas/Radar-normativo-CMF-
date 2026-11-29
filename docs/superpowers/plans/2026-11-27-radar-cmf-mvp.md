# Radar normativo CMF (MVP) Implementation Plan

> **Revisión 28-nov-2026 (costo cero):** el plan original asumía GCP con facturación. Julio fijó que todo debe correr gratis, sin cuenta de facturación: BigQuery Sandbox (proyecto `keen-bazaar-495322-k5`), sin Cloud Storage, sin Vertex AI, sin alertas de presupuesto. Cambios y razones en `docs/decisiones.md`, sección "Costo cero". Texto en este documento ya ajustado.

> **Revisión 28-nov-2026 (alcance mínimo):** es un portafolio de muestra; debe correr gratis y con el mínimo de CPU y tokens. Contenido (chunks, embeddings, BM25, extracción de relaciones, golden set) solo para normas con fecha desde `CONTENT_FROM_YEAR = 2026` (26 NCG, con capa de texto; recortado desde 2020 por la cuota diaria de embeddings de Gemini, ver `docs/decisiones.md`) más Ley 21.521. El grafo y la vigencia siguen cubriendo las 583 normas porque salen de la tabla CMF. Las Tasks 4, 5, 6, 8 y 10 trabajan solo sobre ese subconjunto; "desde 2015" pasa a "desde `CONTENT_FROM_YEAR`". El OCR (`load_pages`) queda implementado pero solo se corre sobre una muestra de 3 a 5 vigentes escaneadas para demostrar el soporte y medir cobertura; no es camino crítico. Detalle en `docs/decisiones.md`, sección "Alcance mínimo".

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Radar que ingiere las NCG de la CMF, modela el grafo modifica/deroga y la vigencia a nivel de norma en BigQuery, responde preguntas con citas validadas vía RAG híbrido y publica una evaluación cuantitativa (relaciones LLM vs columnas oficiales CMF, recall@k, exact match de citas, RAGAS con intervalos).

**Architecture:** Python (paquete `radar_cmf`, src layout) hace ingesta, parsing, chunking, embeddings, retrieval y agente; BigQuery guarda bronze (cargas `WRITE_TRUNCATE` por snapshot) y dbt construye staging/marts del grafo y vigencia. Los PDFs y caches viven en disco local (`data/`); a BigQuery Sandbox solo suben tablas pequeñas con load jobs desde parquet. Retrieval = BM25 local (`bm25s`) + `VECTOR_SEARCH` de BigQuery (fuerza bruta, sin índice vectorial) fusionados con RRF. LLM y embeddings vía Gemini API con clave de Google AI Studio (capa gratuita, sin tarjeta). Todo acceso a LLM/embeddings pasa por protocolos con fakes, así los tests corren offline; las pruebas contra GCP llevan el marcador `gcp`. Dagster orquesta la corrida diaria.

**Tech Stack:** Python 3.12, uv, requests + BeautifulSoup/lxml, pypdf, pydantic v2, google-cloud-bigquery, google-genai (Gemini API con `GEMINI_API_KEY`), bm25s + PyStemmer, LangGraph, ragas + langchain-google-genai, dbt-bigquery, Dagster + dagster-dbt, typer, pytest + responses + fpdf2, ruff, GitHub Actions.

**Spec:** `docs/spec.md` (copia condensada de la página Notion + hechos verificados de la fuente el 27-nov-2026). Fixture real: `tests/fixtures/cmf_ncg_listing_2026-11-27.html`.

**Fuera de este plan:** extracción de obligaciones/plazos, FastAPI `/preguntar` y `/novedades`, alertas semanales, panel de cadencia histórica (cada uno tendrá su propio plan tras cerrar el MVP).

## Global Constraints

- Repo: `/Users/julio/Documents/radar-cmf`, Python `>=3.12`, gestionado con `uv`; ruff igual que merma-retail (`line-length = 140`, `select = ["E","F","I","B","UP","RUF"]`, `ignore = ["RUF001","RUF002","RUF003"]`).
- Identificadores de código en inglés; textos de usuario, prompts y reportes en español. f-strings, `pathlib.Path`, type hints en código compartido.
- ID de norma = stem del PDF CMF en minúsculas (`ncg_583_2026`, `cir_1816_2006`). Leyes: `ley_21521`, `dl_3538`.
- Scraping: User-Agent de Chrome desktop, `Accept-Language: es-CL`, `REQUEST_DELAY_SECONDS = 2.0` entre requests, máximo 3 reintentos con backoff exponencial solo en 5xx/timeout; un 403 levanta `CmfBlockedError` (no se reintenta).
- GCP solo BigQuery Sandbox, proyecto `GCP_PROJECT = "keen-bazaar-495322-k5"` pasado SIEMPRE explícito (`bigquery.Client(project=GCP_PROJECT)`, `bq --project_id=...`, dbt `project:`); el proyecto por defecto de `gcloud` en esta máquina es otro y no se modifica. Sin facturación, sin Cloud Storage, sin Vertex AI, sin Cloud Run. Datasets `radar_cmf_raw` (bronze) y `radar_cmf` (dbt), `location = "US"`. Datos crudos (PDFs, snapshots, caches) en `data/`, ignorado por git.
- Límites del Sandbox: sin DML (`INSERT/UPDATE/DELETE/MERGE`) ni streaming inserts; cargas solo con load jobs `WRITE_TRUNCATE` desde parquet local; dbt solo con materializaciones `table` y `view` (nada `incremental`, `snapshot` ni `merge`); tablas expiran a los 60 días (`default_table_expiration_ms = 5184000000` en ambos datasets; `radar rebuild` rehace todo desde `data/`); 10 GB de almacenamiento y 1 TB de consultas por mes.
- Costo cero: prohibido activar facturación o APIs de pago. Credenciales: `GEMINI_API_KEY` solo en `.env` (ignorado por git) o variable de entorno; nunca en el repo. La capa gratuita de Gemini tiene límites por minuto y por día: todo cliente aplica espera entre requests (`GEMINI_MIN_INTERVAL_SECONDS`, valor según los límites vigentes al implementar) y reintenta 429 con backoff. Embeddings y predicciones cacheados en disco por hash. La evaluación con LLM corre solo a mano en local (`radar eval ...`), nunca en CI.
- Modelos (constantes en `config.py`, verificar al implementar que el modelo exista en la capa gratuita de la Gemini API y reemplazar por el Flash vigente si cambió): `GEMINI_MODEL = "gemini-2.5-flash"`, `EMBEDDING_MODEL = "gemini-embedding-001"`, `EMBEDDING_DIM = 768`, temperatura 0.
- Alcance de contenido: `CONTENT_FROM_YEAR = 2026` en `config.py`; `radar ingest` baja PDFs solo desde ese año (`--since-year`), pero el snapshot y el grafo son completos. Cualquier comando que gaste CPU o cuota de Gemini (OCR, embeddings, extracción, RAGAS) opera solo sobre ese subconjunto, con caché en disco.
- Vigencia y grafo a nivel de norma; nunca por artículo.
- Toda respuesta del agente termina con `DISCLAIMER = "Esta respuesta no constituye asesoría legal."`.
- Semillas: `RANDOM_SEED = 42` en muestreos y bootstrap (1000 remuestreos, IC 95 %).
- Tests offline por defecto: `pytest -m "not gcp"`; los que tocan GCP llevan `@pytest.mark.gcp`.

## Review Focus

1. **Celdas de relación con anclas basura o prefijos raros** (`<a>` vacío al portal, `ofo_`, filas sin PDF): el parser debe extraer solo stems `*.pdf`, aceptar cualquier prefijo `[a-z]+` y derivar el ID de filas sin PDF como `ncg_{numero}_{año}`. Test en Task 1.
2. **PDF escaneado o sin capa de texto:** no puede desaparecer en silencio del índice ni de los denominadores de la evaluación; queda `needs_ocr=True`, cero chunks, y se cuenta aparte en los reportes. Tests en Task 3 y Task 8.
3. **Pregunta por una norma fuera del corpus o derogada:** el agente responde que no está indexada o que está No Vigente (con quién la derogó), nunca inventa. Tests en Task 9.
4. **Variantes de escritura en referencias** (`N°`, `Nº`, `No.`, `n.°`, `ARTICULO`/`Artículo`, "Norma de Carácter General N°532"): `parse_norma_refs` y el chunker las normalizan. Tests en Task 4 y Task 9.
5. **Re-ejecutar la ingesta** el mismo día o cuando la CMF actualiza "Modificada por" de una norma antigua: sin filas duplicadas y con la relación nueva visible (snapshot completo `WRITE_TRUNCATE` + `snapshot_date`; PDFs existentes no se re-descargan). Tests en Task 2 y Task 5.

---

## File Structure

```
radar-cmf/
  pyproject.toml
  src/radar_cmf/
    config.py                 # constantes: URLs, headers, delays, GCP, modelos, rutas
    models.py                 # NormaRecord, Relation, RelationType, PageText, Chunk, NormaRef, ScoredChunk
    ingest/cmf_listing.py     # fetch_listing, parse_listing, CmfBlockedError
    ingest/pdf_downloader.py  # download_pdfs
    ingest/leychile.py        # fetch_ley_xml, parse_ley_xml
    parse/pdf_text.py         # extract_pages, text_layer_ratio, needs_ocr
    parse/chunker.py          # chunk_document
    parse/refs.py             # parse_norma_refs (compartido por chunker, extracción y router)
    load/bigquery_loader.py   # load_dataframe + schemas/*.json
    embed/embedder.py         # Embedder protocol, GeminiEmbedder, FakeEmbedder, embed_chunks
    retrieval/bm25_index.py   # Bm25Index
    retrieval/vector_search.py# build_vector_search_sql, vector_search
    retrieval/hybrid.py       # rrf_fuse, HybridRetriever
    llm/client.py             # LlmClient protocol, GeminiClient, FakeLlm
    extraction/relations.py   # ExtractedRelations, extract_relations
    agent/router.py           # route_question
    agent/graph_repo.py       # GraphRepo protocol, BigQueryGraphRepo
    agent/citations.py        # Answer, Citation, validate_citations
    agent/graph.py            # AgentState, build_agent
    evaluation/relations_eval.py
    evaluation/retrieval_eval.py
    evaluation/ragas_eval.py
    evaluation/report.py
    cli.py                    # typer app "radar"
    prompts/*.md
  orchestration/definitions.py
  dbt/radar_cmf/{dbt_project.yml, models/staging, models/marts, tests}
  scripts/muestrear_pdfs.py
  scripts/generar_preguntas_grafo.py
  eval/golden_set.yaml
  reports/
  tests/  (espejo de src + fixtures/)
  .github/workflows/ci.yml
```

---

### Task 1: Scaffold + parser de la tabla CMF

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.python-version`, `src/radar_cmf/__init__.py`, `src/radar_cmf/config.py`, `src/radar_cmf/models.py`, `src/radar_cmf/ingest/cmf_listing.py`
- Test: `tests/ingest/test_cmf_listing.py` (usa `tests/fixtures/cmf_ncg_listing_2026-11-27.html`, ya guardado)

**Interfaces:**
- Produces:
  - `class RelationType(StrEnum)`: `MODIFICA="modifica"`, `MODIFICADA_POR="modificada_por"`, `DEROGA="deroga"`, `DEROGADA_POR="derogada_por"`
  - `class Relation(BaseModel)`: `source_id: str, target_id: str, relation_type: RelationType, target_fecha: date | None`
  - `class NormaRecord(BaseModel)`: `norma_id: str, tipo: str, numero: int, fecha: date, titulo: str, pdf_url: str | None, vigente_fuente: bool, relations: list[Relation]`
  - `parse_listing(html: str) -> list[NormaRecord]`
  - `config.CMF_BASE_URL = "https://www.cmfchile.cl"`, `config.CMF_LISTING_URL` (URL de la spec con `tiponorma={tipo}`), `config.BROWSER_HEADERS: dict[str, str]`

- [ ] **Step 1: `git init`, `uv init --package`, agregar deps** (`requests beautifulsoup4 lxml pydantic pypdf pandas pyarrow typer tenacity`; dev: `pytest ruff responses fpdf2`). Copiar bloque ruff/pytest de merma-retail y registrar marcador `gcp` en `[tool.pytest.ini_options] markers`.

- [ ] **Step 2: Write the failing tests**

```python
FIXTURE = Path(__file__).parents[1] / "fixtures" / "cmf_ncg_listing_2026-11-27.html"

@pytest.fixture(scope="module")
def records() -> list[NormaRecord]:
    return parse_listing(FIXTURE.read_text(encoding="utf-8"))

def test_parses_all_rows(records):
    assert len(records) == 583
    assert len({r.norma_id for r in records}) == 583

def test_latest_norma(records):
    ncg_583 = next(r for r in records if r.norma_id == "ncg_583_2026")
    assert ncg_583.fecha == date(2026, 11, 27)
    assert ncg_583.pdf_url == "https://www.cmfchile.cl/normativa/ncg_583_2026.pdf"
    assert ncg_583.vigente_fuente is True
    assert ncg_583.relations == []

def test_multiple_refs_ignore_portal_anchors(records):
    ncg_571 = next(r for r in records if r.numero == 571)
    targets = [rel.target_id for rel in ncg_571.relations if rel.relation_type == RelationType.MODIFICA]
    assert targets == ["ncg_431_2019", "ncg_352_2013", "cir_1816_2006"]
    assert [rel.target_fecha for rel in ncg_571.relations if rel.relation_type == RelationType.MODIFICA] == [
        date(2019, 2, 12), date(2013, 10, 21), date(2006, 10, 26)]

def test_no_vigente_and_derogada_por(records):
    ncg_494 = next(r for r in records if r.norma_id == "ncg_494_2023")
    assert ncg_494.vigente_fuente is False
    assert ("ncg_502_2024", RelationType.DEROGADA_POR) in {(x.target_id, x.relation_type) for x in ncg_494.relations}

def test_source_counts_match_spec(records):
    assert sum(not r.vigente_fuente for r in records) == 189
    assert sum(any(x.relation_type == RelationType.DEROGADA_POR for x in r.relations) for r in records) == 156
    assert sum(any(x.relation_type == RelationType.MODIFICA for x in r.relations) for r in records) == 299

def test_rows_without_pdf_get_derived_id(records):
    no_pdf = [r for r in records if r.pdf_url is None]
    assert len(no_pdf) == 3
    assert all(r.norma_id == f"ncg_{r.numero}_{r.fecha.year}" for r in no_pdf)

def test_other_prefixes_kept(records):
    prefixes = {rel.target_id.split("_")[0] for r in records for rel in r.relations}
    assert prefixes >= {"ncg", "cir", "ofc", "ofo"}
```

- [ ] **Step 3: Run** `uv run pytest tests/ingest/test_cmf_listing.py -v` → FAIL (`ModuleNotFoundError`).

- [ ] **Step 4: Implement `parse_listing`** con BeautifulSoup/lxml: filas = `<tr>` con exactamente 18 `<td>` y primer `<td>` == tipo; índices de columna según la spec (9/11/13/15 = número de cada relación, columna siguiente = fechas). Referencias = regex `/([a-z]+_\d+_\d{4})\.pdf` sobre los `href` de la celda (descarta anclas al portal); fechas = regex `\d{2}/\d{2}/\d{4}` en la celda par, emparejadas por posición (`None` si faltan). Vigencia: `vigente_fuente = "novigente" not in re.sub(r"\W", "", celda_17_texto).lower()`. URL PDF = `urljoin(CMF_LISTING_URL, href)`.

- [ ] **Step 5: Run** tests → PASS. `uv run ruff check .` → limpio.

- [ ] **Step 6: Commit** `feat: parser de la tabla de normativa CMF`

---

### Task 2: Fetcher, descarga incremental de PDFs y setup BigQuery Sandbox

**Files:**
- Modify: `src/radar_cmf/ingest/cmf_listing.py` (agregar fetch)
- Create: `src/radar_cmf/ingest/pdf_downloader.py`, `docs/gcp_setup.md`
- Test: `tests/ingest/test_fetch.py`, `tests/ingest/test_pdf_downloader.py`

**Interfaces:**
- Consumes: `NormaRecord`, `config.BROWSER_HEADERS`
- Produces:
  - `class CmfBlockedError(RuntimeError)`
  - `fetch_listing(tipo: str = "NCG", session: requests.Session | None = None) -> str`
  - `class DownloadResult(BaseModel)`: `norma_id: str, path: Path | None, sha256: str | None, status: Literal["downloaded","skipped","failed"], error: str | None`
  - `download_pdfs(records: list[NormaRecord], dest_dir: Path, session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep) -> list[DownloadResult]`
  
- [ ] **Step 1: Write the failing tests** (con `responses`):
  - `test_fetch_sends_browser_headers`: el request registrado lleva `User-Agent` que contiene `"Chrome"` y `Accept-Language` que empieza con `"es-CL"`.
  - `test_fetch_403_raises_blocked`: respuesta 403 → `pytest.raises(CmfBlockedError)` y exactamente 1 llamada (sin reintento).
  - `test_fetch_retries_5xx`: 503, 503, 200 → devuelve el body, 3 llamadas.
  - `test_download_skips_existing`: archivo `ncg_583_2026.pdf` no vacío ya en `tmp_path` → `status == "skipped"`, 0 llamadas HTTP.
  - `test_download_rejects_non_pdf`: body HTML con 200 → `status == "failed"`, archivo no queda en disco.
  - `test_download_records_without_pdf_are_skipped`: `pdf_url=None` → no aparece request; resultado `status == "skipped"`, `path is None`.
  - `test_download_sleeps_between_requests`: 2 descargas → `sleep` llamado con `2.0` entre ellas.

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Implement.** `tenacity` con `retry_if_exception_type((requests.Timeout, ServerError))`, `stop_after_attempt(3)`, `wait_exponential(min=2)`. PDF válido = empieza con `b"%PDF"`; escribir a `*.part` y renombrar.

- [ ] **Step 4: Run** `uv run pytest -m "not gcp" tests/ingest -v` → PASS.

- [ ] **Step 5: Setup BigQuery Sandbox** (documentado en `docs/gcp_setup.md`; sin facturación): con el proyecto `keen-bazaar-495322-k5` (BigQuery API ya habilitada, facturación deshabilitada) crear `radar_cmf_raw` y `radar_cmf` con `bq --project_id=keen-bazaar-495322-k5 mk --dataset --location=US --default_table_expiration=5184000 <dataset>`. No se habilita ninguna otra API ni se cambia el proyecto por defecto de `gcloud`. Verificar: `bq --project_id=keen-bazaar-495322-k5 ls` lista ambos datasets y `bq --project_id=keen-bazaar-495322-k5 show --format=prettyjson radar_cmf_raw` muestra `defaultTableExpirationMs` = `5184000000`. Crear `.env.example` con `GEMINI_API_KEY=` (clave gratuita de Google AI Studio, sin tarjeta; Julio la crea).

- [ ] **Step 6: Corrida real** `uv run radar ingest --limit 20` (comando typer mínimo en `cli.py` que encadena fetch → parse → download → `data/snapshots/normas_{fecha}.parquet`). Esperado: 20 PDFs en `data/pdfs/`, segunda corrida reporta 20 `skipped`.

- [ ] **Step 7: Commit** `feat: fetch con headers y reintentos, descarga incremental de PDFs`

---

### Task 3: Texto de PDFs y decisión de OCR

**Files:**
- Create: `src/radar_cmf/parse/pdf_text.py`, `scripts/muestrear_pdfs.py`, `tests/conftest.py` (genera PDFs fixture con fpdf2)
- Test: `tests/parse/test_pdf_text.py`

**Interfaces:**
- Produces:
  - `class PageText(BaseModel)`: `norma_id: str, page_number: int, text: str` (1-indexado)
  - `extract_pages(pdf_path: Path, norma_id: str) -> list[PageText]`
  - `text_layer_ratio(pages: list[PageText], min_chars: int = 200) -> float`
  - `needs_ocr(pages: list[PageText]) -> bool` (`ratio < 0.5`)
  - fixtures `text_pdf` (3 páginas con texto legal sintético con "Artículo 1", "Artículo 2") y `blank_pdf` (2 páginas sin texto)

- [ ] **Step 1: Tests:** `test_extract_pages_text_pdf` (3 páginas, página 1 contiene `"Artículo 1"`), `test_blank_pdf_needs_ocr` (`needs_ocr(...) is True`, `text_layer_ratio == 0.0`), `test_corrupt_pdf_returns_empty` (bytes basura → `[]`, sin excepción, porque una norma corrupta no debe tumbar la corrida diaria).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** con `pypdf.PdfReader`. **Step 4: Run** → PASS.
- [ ] **Step 5: Muestreo real:** `scripts/muestrear_pdfs.py` toma 20 normas con PDF estratificadas por década (`RANDOM_SEED`), descarga las que falten y escribe `reports/muestreo_ocr.csv` (`norma_id, decada, paginas, text_layer_ratio, needs_ocr`). Run: `uv run python scripts/muestrear_pdfs.py`.
- [ ] **Step 6: Gate de decisión** (anotar resultado en `docs/decisiones.md`): si `needs_ocr` > 20 % de la muestra → abrir mini-plan de OCR con Document AI antes de Task 4 (con estimación de costo por página). Si ≤ 20 % → seguir; esas normas quedan `needs_ocr=True`, sin chunks, y se reportan como cobertura faltante.
- [x] **Resultado del gate (28-nov):** 80 % de la muestra sin capa de texto; Document AI queda descartado (exige facturación) y se implementa OCR local con Tesseract: `src/radar_cmf/parse/ocr.py` con `ocr_pages(pdf_path: Path, norma_id: str, cache_dir: Path = OCR_CACHE_DIR) -> list[PageText]` y `load_pages(pdf_path: Path, norma_id: str, ocr_fn: OcrFn = ocr_pages) -> tuple[list[PageText], bool]` (`ocr_used`). **Las Tasks 4, 5 y 8 consumen `load_pages`, no `extract_pages`.** Detalle y medidas en `docs/decisiones.md`. Datos de idioma en `data/tessdata/` (ver `docs/gcp_setup.md`).

- [ ] **Step 7: Commit** `feat: extracción de texto de PDFs y muestreo de OCR`

---

### Task 4: Chunking por artículo/sección + leyes base de LeyChile

**Files:**
- Create: `src/radar_cmf/parse/refs.py`, `src/radar_cmf/parse/chunker.py`, `src/radar_cmf/ingest/leychile.py`, `tests/fixtures/leychile_21521.xml`
- Test: `tests/parse/test_refs.py`, `tests/parse/test_chunker.py`, `tests/ingest/test_leychile.py`

**Interfaces:**
- Consumes: `PageText`
- Produces:
  - `class NormaRef(BaseModel)`: `tipo: Literal["NCG","CIR","OFC","OFO","LEY","DL"], numero: int`; propiedad `key -> str` (`"NCG-532"`)
  - `parse_norma_refs(text: str) -> list[NormaRef]` (orden de aparición, sin duplicados)
  - `class Chunk(BaseModel)`: `chunk_id: str` (`f"{norma_id}#{ordinal:03d}"`), `norma_id: str, section_label: str, ordinal: int, page_start: int, text: str`
  - `chunk_document(norma_id: str, pages: list[PageText]) -> list[Chunk]`
  - `fetch_ley_xml(id_norma: int) -> str`, `parse_ley_xml(xml: str, norma_id: str) -> list[Chunk]`
  - Constantes: `MAX_CHUNK_CHARS = 2000`, `WINDOW_CHARS = 1500`, `WINDOW_OVERLAP = 200`

- [ ] **Step 1: Tests de refs**

```python
@pytest.mark.parametrize("text, expected", [
    ("Modifica la Norma de Carácter General N°532 de 2025", ["NCG-532"]),
    ("deróguese la NCG Nº 461 y la Circular No. 1816", ["NCG-461", "CIR-1816"]),
    ("según el Oficio Circular n.° 1.234", ["OFC-1234"]),
    ("Ley N° 21.521 y Decreto Ley 3.538", ["LEY-21521", "DL-3538"]),
    ("Sin referencias aquí", []),
])
def test_parse_norma_refs(text, expected):
    assert [ref.key for ref in parse_norma_refs(text)] == expected
```

- [ ] **Step 2: Tests de chunker:**
  - `test_splits_on_articulo_headings`: texto con `"Encabezado..."`, `"ARTICULO 1°.-"`, `"Artículo 2."`, `"Artículo único transitorio."` → labels `["Encabezado", "Artículo 1", "Artículo 2", "Artículo único transitorio"]`.
  - `test_splits_on_roman_sections`: `"I. INTRODUCCIÓN"`, `"II. NORMAS"` sin artículos → `["Sección I", "Sección II"]`.
  - `test_long_section_split_with_overlap`: sección de 4000 chars → labels `"Artículo 1 (parte 1)"`, `"(parte 2)"`, `"(parte 3)"`; cada `len(text) <= 1500`; fin de parte 1 se repite (200 chars) al inicio de parte 2.
  - `test_no_structure_falls_back_to_windows`: labels `"Fragmento 1"`, `"Fragmento 2"`.
  - `test_page_start_tracks_page`: el chunk de `"Artículo 2"` que arranca en la página 3 tiene `page_start == 3`.
  - `test_empty_pages_no_chunks`: `chunk_document("x", [])` y páginas con texto vacío → `[]`.
- [ ] **Step 3: Fixture LeyChile:** descargar `https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=1187323` a `tests/fixtures/leychile_21521.xml`, inspeccionar el XML y fijar en el test los primeros 2 `section_label` reales y el total de artículos. Buscar el `idNorma` del DL 3.538 en leychile.cl y anotarlo en `config.LEYES_BASE = {"ley_21521": 1187323, "dl_3538": <id>}`.
- [ ] **Step 4: Run** → FAIL. **Step 5: Implement.** Regex de artículo: `(?im)^\s*art[ií]culo\s+(\d+|[úu]nico|[a-záéíóú]+)\s*[°º]?\s*(transitorio)?\s*[.:\-–]*`; sección: `(?m)^\s*([IVXL]{1,6})\.\s+[A-ZÁÉÍÓÚ]`. Label normalizado con capitalización `"Artículo {x}"`. Prioridad: si hay artículos se usan artículos; si no, secciones; si no, ventanas.
- [ ] **Step 6: Run** → PASS. **Step 7: Commit** `feat: chunking por artículo y leyes base LeyChile`

---

### Task 5: Carga bronze a BigQuery + dbt de grafo y vigencia

**Files:**
- Create: `src/radar_cmf/load/bigquery_loader.py`, `src/radar_cmf/load/schemas/{raw_normas,raw_relaciones,raw_chunks}.json`, `dbt/radar_cmf/dbt_project.yml`, `dbt/radar_cmf/models/staging/{stg_normas,stg_relaciones,stg_chunks}.sql`, `dbt/radar_cmf/models/marts/{mart_grafo_normas,mart_vigencia}.sql`, `dbt/radar_cmf/models/{staging,marts}/schema.yml`, `dbt/radar_cmf/tests/{assert_aristas_asimetricas.sql,assert_vigencia_inconsistente.sql}`, `dbt/ci/profiles.yml`
- Test: `tests/load/test_bigquery_loader.py`

**Interfaces:**
- Consumes: `NormaRecord`, `Chunk`, `needs_ocr`
- Produces:
  - `records_to_frames(records: list[NormaRecord], snapshot_date: date, ocr_flags: dict[str, bool]) -> tuple[pd.DataFrame, pd.DataFrame]` (normas con columna `needs_ocr`, relaciones)
  - `chunks_to_frame(chunks: list[Chunk]) -> pd.DataFrame`
  - `load_dataframe(df: pd.DataFrame, table: str, client: bigquery.Client | None = None) -> int` (`WRITE_TRUNCATE`, schema desde `schemas/{table}.json`, devuelve filas cargadas)
  - `radar_cmf.mart_grafo_normas`: `from_id, to_id, edge_type ('modifica'|'deroga'), declared_in_source BOOL, declared_in_target BOOL`
  - `radar_cmf.mart_vigencia`: `norma_id, vigente_fuente BOOL, derogada_por ARRAY<STRING>, vigente_calculada BOOL, inconsistente BOOL`

- [ ] **Step 1: Tests offline:** `test_frames_from_fixture` (normas 583 filas, relaciones con columnas `source_id,target_id,relation_type,target_fecha,snapshot_date`, sin duplicados en `(source_id,target_id,relation_type)`), `test_rerun_same_snapshot_is_idempotent` (dos llamadas → frames iguales), `test_ocr_norma_flagged_in_normas_frame` (norma con `ocr_flags[id] = True` y 0 chunks: `normas_df.loc[id, "needs_ocr"]` es `True` y no aparece en el frame de chunks). `test_load_dataframe_truncates` marcado `gcp`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** loader. **Step 4: Run** → PASS.
- [ ] **Step 5: dbt.** `uv add dbt-bigquery`; `dbt init` en `dbt/radar_cmf`, sources = `radar_cmf_raw`. Lógica de aristas canónicas (dirección "emisor → afectada"):

```sql
WITH declared AS (
    SELECT source_id AS from_id, target_id AS to_id, 'modifica' AS edge_type, 'source' AS side
    FROM {{ ref('stg_relaciones') }} WHERE relation_type = 'modifica'
    UNION ALL
    SELECT target_id, source_id, 'modifica', 'target'
    FROM {{ ref('stg_relaciones') }} WHERE relation_type = 'modificada_por'
    -- idem deroga / derogada_por
)
SELECT
    from_id, to_id, edge_type,
    LOGICAL_OR(side = 'source') AS declared_in_source,
    LOGICAL_OR(side = 'target') AS declared_in_target
FROM declared
GROUP BY from_id, to_id, edge_type
```

  `mart_vigencia`: `vigente_calculada = NOT EXISTS arista deroga entrante`; `inconsistente = vigente_fuente != vigente_calculada`.
- [ ] **Step 6: Tests dbt en `schema.yml`:** `unique`+`not_null` en `stg_normas.norma_id` y `stg_chunks.chunk_id`; `accepted_values` en `edge_type`; `relationships` de `mart_grafo_normas.from_id` a `stg_normas.norma_id` con `where: "from_id LIKE 'ncg_%'"`; singulares `assert_aristas_asimetricas` y `assert_vigencia_inconsistente` con `config(severity='warn')` (son hallazgos de la fuente, no errores del pipeline).
- [ ] **Step 7: Corrida real:** `uv run radar ingest` (snapshot completo, PDFs desde `CONTENT_FROM_YEAR`) → `radar load` → `dbt build --project-dir dbt/radar_cmf` (perfil con `project: keen-bazaar-495322-k5`, `location: US`; todos los modelos `table` o `view`). Esperado: errores 0; warnings con conteos. Anotar en `docs/decisiones.md` el n° de aristas asimétricas y de normas inconsistentes (la fuente ya muestra 19 vigentes con "Derogada por"; `mart_vigencia` debe reportar al menos esas 19).
- [ ] **Step 8: Commit** `feat: carga bronze y modelo dbt del grafo y vigencia`

---

### Task 6: Embeddings y búsqueda vectorial en BigQuery

**Files:**
- Create: `src/radar_cmf/embed/embedder.py`, `src/radar_cmf/retrieval/vector_search.py`, `src/radar_cmf/models.py` (agregar `ScoredChunk`), `src/radar_cmf/load/schemas/raw_embeddings.json`
- Test: `tests/embed/test_embedder.py`, `tests/retrieval/test_vector_search.py`

**Interfaces:**
- Consumes: `Chunk`, `load_dataframe`
- Produces:
  - `class Embedder(Protocol)`: `embed(texts: list[str], task_type: Literal["RETRIEVAL_DOCUMENT","RETRIEVAL_QUERY"]) -> list[list[float]]`
  - `GeminiEmbedder(model: str = EMBEDDING_MODEL, dim: int = EMBEDDING_DIM)`; `FakeEmbedder(dim: int = 16)` determinista por hash
  - `embed_chunks(chunks: list[Chunk], embedder: Embedder, cache_path: Path) -> pd.DataFrame` (`chunk_id, text_sha256, embedding`; solo llama al embedder para hashes ausentes del cache parquet)
  - `class ScoredChunk(BaseModel)`: `chunk_id: str, norma_id: str, section_label: str, text: str, score: float`
  - `build_vector_search_sql(top_k: int) -> str`; `vector_search(query: str, embedder: Embedder, top_k: int, client: bigquery.Client) -> list[ScoredChunk]`

- [ ] **Step 1: Tests:** `test_fake_embedder_deterministic_and_normalized` (misma entrada → mismo vector, norma L2 ≈ 1), `test_embed_chunks_uses_cache` (segunda llamada con mismos chunks → embedder llamado 0 veces; cambiar texto de 1 chunk → 1 llamada), `test_vector_search_sql` (contiene `VECTOR_SEARCH(`, `distance_type => 'COSINE'`, `top_k => 8` y parámetro `@query_embedding`; une con `stg_chunks` para traer `text` y `section_label`), `test_gemini_embedder_dim` marcado `gcp` (requiere `GEMINI_API_KEY`) (`len(vec) == 768`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** `GeminiEmbedder`: `google.genai.Client(api_key=os.environ["GEMINI_API_KEY"])`, `embed_content(..., config=EmbedContentConfig(task_type=..., output_dimensionality=768))`, normalizar L2. Verificar al implementar el máximo de textos por request y los límites de la capa gratuita de `gemini-embedding-001`, fijar `config.EMBED_BATCH_SIZE` y `GEMINI_MIN_INTERVAL_SECONDS`, y recordar que la capa gratuita puede usar los textos para mejorar productos de Google: aceptable aquí porque el corpus es normativa pública. `score = 1 - distance`.
- [ ] **Step 4: Run** → PASS. **Step 5: Corrida real:** `radar embed` y `radar load --table raw_embeddings`; anotar n° de chunks, tamaño de la tabla frente a los 10 GB del Sandbox y tiempo total en `docs/decisiones.md`. Confirmar con una consulta real que `VECTOR_SEARCH` sin índice vectorial funciona en el Sandbox; si no, ruling y fallback a similitud coseno calculada con `ML.DISTANCE`/SQL o en Python.
- [ ] **Step 6: Commit** `feat: embeddings cacheados y VECTOR_SEARCH en BigQuery`

---

### Task 7: BM25 + fusión híbrida RRF

**Files:**
- Create: `src/radar_cmf/retrieval/bm25_index.py`, `src/radar_cmf/retrieval/hybrid.py`
- Test: `tests/retrieval/test_bm25.py`, `tests/retrieval/test_hybrid.py`

**Interfaces:**
- Consumes: `Chunk`, `ScoredChunk`, `vector_search`
- Produces:
  - `Bm25Index.build(chunks: list[Chunk]) -> Bm25Index`, `.save(path: Path)`, `Bm25Index.load(path: Path)`, `.search(query: str, k: int) -> list[ScoredChunk]`
  - `rrf_fuse(rankings: list[list[ScoredChunk]], k: int = 60) -> list[ScoredChunk]` (score = Σ 1/(k + rank), rank 1-indexado)
  - `class HybridRetriever`: `__init__(bm25: Bm25Index, vector_fn: Callable[[str, int], list[ScoredChunk]], mode: Literal["bm25","vector","hybrid"] = "hybrid", candidates: int = 30)`, `.search(query: str, top_k: int = 8) -> list[ScoredChunk]`

- [ ] **Step 1: Tests:** `test_bm25_spanish_stemming` (chunk con "modificaciones" se recupera con query "modificar"), `test_bm25_roundtrip_save_load`, `test_rrf_prefers_docs_in_both_lists` (doc 2.º en ambas listas supera a doc 1.º en una sola), `test_rrf_score_value` (`1/61 + 1/62` exacto), `test_hybrid_modes` (`mode="bm25"` no llama `vector_fn`), `test_hybrid_dedupes_chunk_ids`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** con `bm25s.tokenize(..., stopwords="es", stemmer=Stemmer.Stemmer("spanish"))`. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: BM25 en español y retrieval híbrido con RRF`

Reranking queda fuera: se agrega solo si en Task 10 `recall@8` por fragmento del modo híbrido queda bajo 0,80.

---

### Task 8: Extracción LLM de relaciones y evaluación vs columnas CMF

**Files:**
- Create: `src/radar_cmf/llm/client.py`, `src/radar_cmf/extraction/relations.py`, `src/radar_cmf/prompts/extraer_relaciones.md`, `src/radar_cmf/evaluation/relations_eval.py`
- Test: `tests/extraction/test_relations.py`, `tests/evaluation/test_relations_eval.py`

**Interfaces:**
- Consumes: `PageText`, `NormaRef`, `needs_ocr`, `NormaRecord.relations`
- Produces:
  - `class LlmClient(Protocol)`: `generate_json(prompt: str, schema: type[T]) -> T`; `GeminiClient(model: str = GEMINI_MODEL)`; `FakeLlm(responses: list[BaseModel])`
  - `class ExtractedRelations(BaseModel)`: `modifica: list[NormaRef], deroga: list[NormaRef]`
  - `build_relations_input(pages: list[PageText], max_chars: int = 12000) -> str` (primeras 3 + últimas 2 páginas, sin duplicar si el PDF tiene ≤ 5)
  - `extract_relations(norma_id: str, pages: list[PageText], llm: LlmClient) -> ExtractedRelations`
  - `truth_from_records(records: list[NormaRecord]) -> dict[str, dict[str, set[str]]]` (`{norma_id: {"modifica": {"NCG-532"}, "deroga": {...}}}`, solo lo declarado en la fila emisora; claves `TIPO-NUMERO`)
  - `class RelationMetrics(BaseModel)`: `relation_type: str, precision: float, recall: float, f1: float, ci_f1: tuple[float, float], n_docs: int, n_excluded_ocr: int`
  - `evaluate_relations(predictions: dict[str, ExtractedRelations], truth: dict[str, dict[str, set[str]]], excluded_ocr: set[str]) -> list[RelationMetrics]`
  - `discrepancies(predictions, truth) -> pd.DataFrame` (`norma_id, relation_type, key, kind ('falso_positivo'|'falso_negativo')`)

- [ ] **Step 1: Tests:**

```python
def test_micro_metrics():
    truth = {"ncg_582_2026": {"modifica": {"NCG-532"}, "deroga": set()},
             "ncg_571_2026": {"modifica": {"NCG-431", "NCG-352", "CIR-1816"}, "deroga": set()}}
    preds = {"ncg_582_2026": ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=532)], deroga=[]),
             "ncg_571_2026": ExtractedRelations(modifica=[NormaRef(tipo="NCG", numero=431), NormaRef(tipo="NCG", numero=999)], deroga=[])}
    modifica = next(m for m in evaluate_relations(preds, truth, excluded_ocr=set()) if m.relation_type == "modifica")
    assert modifica.precision == pytest.approx(2 / 3)
    assert modifica.recall == pytest.approx(2 / 4)
    assert modifica.n_docs == 2

def test_ocr_docs_excluded_and_counted(): ...  # norma en excluded_ocr no entra al denominador; n_excluded_ocr == 1
def test_missing_prediction_counts_as_all_false_negatives(): ...  # falla del LLM ≠ predicción vacía silenciosa: recall baja
def test_discrepancies_kinds(): ...  # NCG-999 → falso_positivo; NCG-352 y CIR-1816 → falso_negativo
def test_build_relations_input_short_pdf_no_duplicates(): ...
def test_extract_relations_with_fake_llm(): ...  # prompt contiene el texto de la página 1; devuelve el schema
```

- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** `GeminiClient` (Gemini API con `GEMINI_API_KEY`, espera mínima entre requests y reintento de 429 con backoff) con `response_mime_type="application/json"`, `response_schema=schema`, `temperature=0`; reintento 1 vez si la validación Pydantic falla. Prompt: "lista solo las normas que este documento modifica o deroga explícitamente; no incluyas normas solo citadas como contexto". Bootstrap por documento con `RANDOM_SEED`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Corrida real** `radar eval relaciones --desde 2026`: todas las NCG ≥ `CONTENT_FROM_YEAR` con PDF (~26). Salidas: `reports/relaciones_eval.json`, `reports/relaciones_discrepancias.csv`, caché de predicciones en `data/cache/relaciones/{norma_id}.json` (no re-llamar al LLM). Revisar a mano 15 discrepancias y clasificarlas en `docs/decisiones.md` (error LLM / error o vacío de la tabla CMF / referencia ambigua): es la narrativa principal del README.
- [ ] **Step 6: Commit** `feat: extracción de relaciones con Gemini y evaluación contra columnas CMF`

---

### Task 9: Agente LangGraph con citas validadas + CLI `preguntar`

**Files:**
- Create: `src/radar_cmf/agent/{router,graph_repo,citations,graph}.py`, `src/radar_cmf/prompts/responder.md`
- Modify: `src/radar_cmf/cli.py`
- Test: `tests/agent/test_router.py`, `tests/agent/test_citations.py`, `tests/agent/test_graph.py`

**Interfaces:**
- Consumes: `parse_norma_refs`, `HybridRetriever`, `LlmClient`, marts de Task 5
- Produces:
  - `route_question(question: str) -> tuple[Literal["grafo","contenido"], list[NormaRef]]` (grafo si hay ≥ 1 ref y alguna raíz `modific|derog|vigen|reemplaz`)
  - `class GraphFact(BaseModel)`: `norma_id: str, in_corpus: bool, vigente_fuente: bool | None, modifica: list[str], modificada_por: list[str], deroga: list[str], derogada_por: list[str]`
  - `class GraphRepo(Protocol)`: `facts(refs: list[NormaRef]) -> list[GraphFact]`; `BigQueryGraphRepo(client)`; `InMemoryGraphRepo(records: list[NormaRecord])` (para tests y fallback offline)
  - `class Citation(BaseModel)`: `norma_id: str, section_label: str`; `class Answer(BaseModel)`: `text: str, citations: list[Citation]`
  - `validate_citations(answer: Answer, contexts: list[ScoredChunk], facts: list[GraphFact]) -> Answer`
  - `NO_EVIDENCE_MESSAGE = "No encontré respaldo en la normativa indexada para responder esta pregunta."`; para grafo, `section_label = "Tabla de normativa CMF"`
  - `class AgentState(TypedDict)`: `question, route, refs, contexts, facts, answer`
  - `build_agent(retriever: HybridRetriever, llm: LlmClient, graph_repo: GraphRepo) -> CompiledStateGraph`; nodos `route → (graph_lookup | retrieve) → answer → validate`
  - CLI: `radar preguntar "<pregunta>"` imprime respuesta, citas y disclaimer

- [ ] **Step 1: Tests:**
  - Router: `"¿Qué normas modificó la NCG 571?"` → `("grafo", [NCG-571])`; `"¿Está vigente la Norma de Carácter General Nº 494?"` → grafo; `"¿Qué debe reportar un proveedor de servicios Fintec?"` → `("contenido", [])`; `"¿Qué exige el artículo 3 de la NCG 502?"` → contenido (ref sin raíz de grafo).
  - Citations: cita a `(ncg_502_2024, "Artículo 3")` presente en contexts → se mantiene; cita inventada → se elimina; todas inválidas en contenido → `text == NO_EVIDENCE_MESSAGE`; toda respuesta termina con `DISCLAIMER`.
  - Grafo (con `InMemoryGraphRepo` del fixture y `FakeLlm`): pregunta por NCG 494 → respuesta menciona `"No Vigente"` y `ncg_502_2024`; pregunta por `NCG 9999` → `in_corpus=False` y respuesta dice que no está indexada, sin llamar a `retriever`.
  - Contenido: `FakeLlm` devuelve cita válida → `answer.citations` no vacío y `retriever.search` llamado 1 vez.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** con `langgraph.graph.StateGraph`; router determinista (sin LLM). En la ruta grafo, el LLM solo redacta a partir de `facts` serializados. **Step 4: Run** → PASS.
- [ ] **Step 5: Smoke real:** `uv run radar preguntar "¿Qué normas modificó la NCG 571?"` → lista las 3 y cita "Tabla de normativa CMF".
- [ ] **Step 6: Commit** `feat: agente LangGraph con router, grafo y citas validadas`

---

### Task 10: Golden set, métricas deterministas y RAGAS con intervalos

**Files:**
- Create: `scripts/generar_preguntas_grafo.py`, `eval/golden_set.yaml`, `src/radar_cmf/evaluation/{retrieval_eval,ragas_eval,report}.py`
- Test: `tests/evaluation/test_retrieval_eval.py`, `tests/evaluation/test_golden_set.py`, `tests/evaluation/test_report.py`

**Interfaces:**
- Consumes: `HybridRetriever` (3 modos), agente de Task 9, `RelationMetrics`
- Produces:
  - `class GoldenItem(BaseModel)`: `id: str, route: Literal["grafo","contenido"], question: str, expected_norma_ids: list[str], expected_sections: list[Citation], reference_answer: str`
  - `load_golden_set(path: Path) -> list[GoldenItem]`
  - `recall_at_k(retrieved: list[ScoredChunk], expected: list[Citation], k: int, level: Literal["norma","seccion"]) -> float`
  - `citation_exact_match(answer: Answer, expected: list[Citation]) -> bool` (≥ 1 cita esperada exacta)
  - `run_retrieval_eval(items: list[GoldenItem], retrievers: dict[str, HybridRetriever], ks: tuple[int, ...] = (1, 3, 5, 8)) -> pd.DataFrame`
  - `run_ragas(samples: list[dict], runs: int = 3) -> pd.DataFrame` (`metric, mean, ci_low, ci_high, run_std`; métricas faithfulness, answer_relevancy, context_precision)
  - `write_report(path: Path, relations: list[RelationMetrics], retrieval: pd.DataFrame, ragas: pd.DataFrame, router_accuracy: float) -> None`
  - CLI: `radar eval retrieval`, `radar eval ragas`, `radar eval report`, `radar eval all`

- [ ] **Step 1: Tests:** `recall_at_k` a nivel norma vs sección con un caso donde la norma está en top-3 pero la sección no (0 vs 1); `citation_exact_match` sensible a `section_label`; `test_golden_set_valid` (archivo carga, 50 ≤ n ≤ 80, ≥ 15 grafo y ≥ 35 contenido, ids únicos, todo `expected_norma_ids` existe en el fixture o en `LEYES_BASE`); `test_report_contains_sections` (markdown con encabezados "Relaciones", "Retrieval", "RAGAS", "Limitaciones" y celdas con IC formateados `0,72 [0,65–0,79]`).
- [ ] **Step 2: Run** → FAIL (falta golden set y módulos).
- [ ] **Step 3: Preguntas de grafo automáticas:** `scripts/generar_preguntas_grafo.py` toma 20 normas de `mart_grafo_normas` (estratificadas modifica/deroga/vigencia, `RANDOM_SEED`) y escribe ítems con respuesta determinista.
- [ ] **Step 4: Preguntas de contenido (trabajo humano, ~4 h):** Julio redacta 40 preguntas sobre NCG recientes de Fintec, bancos y fondos + Ley 21.521, cada una con `expected_sections` verificadas abriendo el PDF. Regla: no mirar los resultados del retriever al redactar (evita sesgo).
- [ ] **Step 5: Implement** módulos. RAGAS: fijar versión en `pyproject.toml`, juez Gemini vía `langchain-google-genai` (clave AI Studio) envuelto en el wrapper LLM/embeddings de ragas (verificar nombres de import en la versión fijada). IC = bootstrap sobre preguntas agrupando las 3 corridas; `run_std` = desviación entre medias de corrida.
- [ ] **Step 6: Run** tests → PASS.
- [ ] **Step 7: Corrida real** `uv run radar eval all` → `reports/eval_report.md` con: métricas de relaciones (Task 8), tabla de recall@k × modo (bm25/vector/hybrid), exact match de citas, accuracy del router, RAGAS con IC, cobertura OCR y limitaciones (golden set sin experto legal). Si `recall@8` sección del híbrido < 0,80, abrir tarea de reranking.
- [ ] **Step 8: Commit** `feat: golden set y evaluación de retrieval y RAGAS con intervalos`

---

### Task 11: Orquestación Dagster, CI y README

**Files:**
- Create: `orchestration/definitions.py`, `.github/workflows/ci.yml`, `README.md`, `dbt/ci/profiles.yml`
- Test: `tests/orchestration/test_definitions.py`

**Interfaces:**
- Consumes: funciones de Tasks 1–7 (cada asset envuelve una)
- Produces:
  - Assets: `cmf_listing_snapshot → pdf_files → chunks → bronze_tables → dbt_assets → embeddings → bm25_index`
  - `daily_ingest_schedule`: cron `0 7 * * *`, `execution_timezone="America/Santiago"`
  - `defs: dagster.Definitions`

- [ ] **Step 1: Tests:** `test_definitions_load` (`defs.get_job_def("daily_ingest")` existe), `test_asset_order` (`bm25_index` depende transitivamente de `cmf_listing_snapshot`), `test_schedule_timezone`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** con `dagster` + `dagster-dbt` (`DbtProject` apuntando a `dbt/radar_cmf`). **Step 4: Run** → PASS; `uv run dagster dev -f orchestration/definitions.py` y materializar todo una vez a mano.
- [ ] **Step 5: CI:** `ci.yml` en push/PR: `uv sync`, `ruff check`, `pytest -m "not gcp"`, `dbt parse` con `DBT_PROFILES_DIR=dbt/ci` (perfil BigQuery `method: oauth` con proyecto ficticio; `parse` no conecta; CI no usa credenciales). No hay `eval.yml`: la evaluación usa la capa gratuita de Gemini y se corre solo en local; `reports/eval_report.md` se versiona en el repo.
- [ ] **Step 6: README:** problema, arquitectura (mermaid de la spec actualizado a Dagster), cómo correr, **tabla de resultados copiada de `reports/eval_report.md`**, hallazgos de la fuente (aristas asimétricas, vigencias inconsistentes, discrepancias clasificadas), costo real del mes, disclaimer legal, y "fuera de alcance". Reemplazar el gancho "6 NCG en un mes" por NCG por año calculadas con `mart_vigencia`/`stg_normas`.
- [ ] **Step 7: Verificación final:** `uv run ruff check . && uv run pytest -m "not gcp"` limpio; CI verde en GitHub; `dbt build` sin errores.
- [ ] **Step 8: Commit** `feat: orquestación Dagster, CI y README con resultados`

---

## Calendario de referencia (~10 h/sem)

| Semana | Tasks | Hito |
|---|---|---|
| 1 | 1, 2 | Ingesta incremental y datasets en BigQuery Sandbox |
| 2 | 3, 4 | Decisión OCR y chunks |
| 3–4 | 5, 6 | Grafo/vigencia en dbt, embeddings |
| 5 | 7, 8 | Retrieval híbrido, evaluación de relaciones |
| 6 | 9, 10, 11 | Agente, golden set, reporte y README (cierre MVP) |
