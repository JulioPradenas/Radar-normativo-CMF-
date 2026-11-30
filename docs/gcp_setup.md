# Setup GCP (costo cero)

Solo BigQuery Sandbox, sin facturación. Proyecto: `keen-bazaar-495322-k5` (BigQuery API habilitada, facturación deshabilitada).

El proyecto por defecto de `gcloud` en esta máquina es otro: pasar siempre el proyecto explícito (`bq --project_id=keen-bazaar-495322-k5 ...`, `bigquery.Client(project=GCP_PROJECT)`).

## Datasets (creados el 28-nov-2026)

```bash
P=keen-bazaar-495322-k5
for d in radar_cmf_raw radar_cmf; do
  bq --project_id=$P mk --dataset --location=US --default_table_expiration=5184000 $P:$d
done
```

Verificado: ambos en `US`, `defaultTableExpirationMs = 5184000000` (60 días, el máximo del Sandbox).

## Límites del Sandbox que condicionan el diseño

- Sin DML ni streaming inserts: las tablas se cargan con load jobs `WRITE_TRUNCATE` desde parquet local; dbt solo con `table` y `view`.
- Las tablas expiran a los 60 días: `radar rebuild` las regenera desde `data/`.
- 10 GB de almacenamiento y 1 TB de consultas al mes.
- Sin Cloud Storage, Vertex AI ni Cloud Run: PDFs y caches en `data/`.

## Gemini API

Clave gratuita de Google AI Studio (sin tarjeta) en `.env` como `GEMINI_API_KEY` (ver `.env.example`). Se necesita desde Task 6.

## OCR local (Tesseract)

Requiere `tesseract` (ya instalado con Homebrew) y el idioma español en `data/tessdata/` (ignorado por git):

```bash
mkdir -p data/tessdata
curl -sSL -o data/tessdata/spa.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata
```
