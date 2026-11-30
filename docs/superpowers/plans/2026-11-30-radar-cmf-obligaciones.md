# Obligaciones y plazos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extraer obligaciones y plazos de las normas indexadas, evaluarlas contra un golden chico y que el agente las cite sin inventar el plazo.

**Architecture:** Un LLM call por `norma_id` sobre sus chunks (máx. 12.000 caracteres), JSON `ExtractedObligaciones`, caché en disco, bronze `raw_obligaciones` + `stg_obligaciones`, ruta `obligaciones` del agente que arma el texto desde hechos (igual que el grafo).

**Tech Stack:** El del MVP (`FakeLlm` / `GeminiClient`, pydantic, dbt table/view, typer, pytest).

**Spec:** `docs/spec-obligaciones.md`

## Global Constraints

Las del MVP en `docs/spec.md` y `docs/decisiones.md` (costo cero, `CONTENT_FROM_YEAR = 2026`, disclaimer, tests `not gcp`).

## Review Focus

1. Chunks sin “deberá/plazo”: el extractor puede devolver lista vacía; no inventa obligaciones.
2. Pregunta de plazo sobre una norma no indexada: “no está indexada”, sin LLM.
3. Pregunta de plazo sobre norma indexada sin obligaciones extraídas: mensaje de falta de respaldo.
4. Plazo en el golden y plazo extraído: matching casefold/strip; “seis meses” ≠ “6 meses” cuenta como miss (se declara).
5. Ruta grafo gana si la pregunta también dice “vigente/modifica”.

---

### Task 1: Modelo y extractor

**Files:**
- Create: `src/radar_cmf/extraction/obligations.py`, `src/radar_cmf/prompts/extraer_obligaciones.md`
- Modify: `src/radar_cmf/models.py`
- Test: `tests/extraction/test_obligations.py`

**Interfaces:**
- Produces: `Obligacion(norma_id, section_label, sujeto, deber, plazo: str | None)`, `ExtractedObligaciones(obligaciones: list[Obligacion])`, `build_obligations_input(chunks: list[Chunk], max_chars: int = 12000) -> str`, `extract_obligations(chunks: list[Chunk], llm: LlmClient) -> list[Obligacion]` (una llamada LLM por norma_id; estampa `norma_id` en cada ítem).

- [ ] **Step 1:** Tests `test_build_obligations_input_truncates`, `test_extract_obligations_stamps_norma_id`, `test_extract_obligations_empty_chunks_skips_llm`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement + prompt: solo deberes explícitos; `plazo` null si el texto no lo dice; no parafrasear el plazo.
- [ ] **Step 4:** Run → PASS. Commit `feat: extractor de obligaciones y plazos desde chunks`

---

### Task 2: Golden y evaluación

**Files:**
- Create: `eval/golden_obligaciones.yaml`, `src/radar_cmf/evaluation/obligations_eval.py`
- Modify: `src/radar_cmf/cli.py`, `src/radar_cmf/evaluation/report.py`
- Test: `tests/evaluation/test_obligations_eval.py`

**Interfaces:**
- Consumes: `extract_obligations`, `Obligacion`
- Produces: `evaluate_obligaciones(predicted: list[Obligacion], golden: list[Obligacion]) -> ObligationMetrics` con precision/recall/f1 y `ci_f1`; clave `(norma_id, section_label)` y plazo casefold si golden.plazo no es null. CLI `radar eval obligaciones`.

Golden mínimo (Ley 21.521, labels del parser): Artículo 19 plazo seis meses (inscripción proveedores de información); Artículo 12 políticas de gobierno y riesgos (plazo null). Completar hasta 8 ítems del fixture `tests/fixtures/leychile_21521.xml`.

- [ ] **Step 1:** Tests de matching y de F1 1.0 cuando predicted == golden.
- [ ] **Step 2–4:** Implement, PASS, commit `feat: evaluación de obligaciones contra golden de la Ley Fintec`

---

### Task 3: Bronze y dbt

**Files:**
- Create: `src/radar_cmf/load/schemas/raw_obligaciones.json`, `dbt/radar_cmf/models/staging/stg_obligaciones.sql`
- Modify: `src/radar_cmf/load/bigquery_loader.py`, `src/radar_cmf/cli.py`, `dbt/radar_cmf/models/staging/sources.yml`, `dbt/radar_cmf/models/schema.yml`
- Test: `tests/load/test_obligaciones_frame.py`

**Interfaces:**
- Produces: `obligaciones_to_frame(items: list[Obligacion]) -> DataFrame`; `radar load` sube `raw_obligaciones` si existe `data/cache/obligaciones/`; `stg_obligaciones` view; unique+not_null `obligacion_id` = `norma_id#section_label#ordinal`.

- [ ] **Step 1–4:** Tests de frame e idempotencia. Commit `feat: bronze y staging de obligaciones`

---

### Task 4: Ruta del agente y CLI extract

**Files:**
- Create: `src/radar_cmf/agent/obligation_repo.py`
- Modify: `src/radar_cmf/agent/router.py`, `src/radar_cmf/agent/graph.py`, `src/radar_cmf/cli.py`, `README.md`, `docs/decisiones.md`
- Test: `tests/agent/test_router.py`, `tests/agent/test_graph.py`

**Interfaces:**
- Produces: `route_question` → `"grafo" | "obligaciones" | "contenido"`; `InMemoryObligationRepo.for_norma(norma_id: str) -> list[Obligacion]`; respuesta templated + citas `section_label`; `radar extract obligaciones` cachea JSON.

- [ ] **Step 1:** Tests: plazo+NCG 494 derogada no retrieve; plazo+ley indexada cita Artículo 19; grafo gana a obligaciones.
- [ ] **Step 2–4:** Implement, PASS, README una fila de métricas si hay corrida local, si no “pendiente de cuota”. Commit `feat: agente responde plazos desde obligaciones extraídas`
