# Fase 2: obligaciones y plazos

Alcance mínimo del portafolio, mismo recorte de contenido (`CONTENT_FROM_YEAR = 2026` + Ley 21.521) y costo cero.

## Qué hace

Extrae de cada norma indexada las obligaciones explícitas (quién, qué debe hacer, plazo si el texto lo dice), las evalúa contra un golden chico escrito a mano, las carga a BigQuery y el agente responde preguntas de plazo/deber con esos hechos y cita `section_label`, sin que el LLM invente el plazo.

## Qué no hace

FastAPI, alertas, panel de cadencia, consolidado por artículo, obligaciones de normas fuera del índice de contenido.

## Evaluación

Golden de ~8 obligaciones tomadas del XML de la Ley 21.521 (fixture del repo) más 1–2 de NCG 2026 si hay PDF local. Precisión/recall/F1 a nivel de `(norma_id, section_label)` con plazo coincidente si el golden trae plazo. Sin experto legal; declararlo en el README.
