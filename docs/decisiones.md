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
- Límites vigentes de la capa gratuita de Gemini (modelo, RPM, RPD) para extracción de relaciones (~250 NCG desde 2015), embeddings y RAGAS.
- Que `VECTOR_SEARCH` sin índice funcione en el Sandbox (Task 6).
- La capa gratuita puede usar los datos enviados para mejorar productos de Google: aceptable, el corpus es normativa pública.
- El proyecto por defecto de `gcloud` en esta máquina es otro (`csa-obra-jp`): todo comando y cliente de este proyecto pasa el proyecto explícito.
