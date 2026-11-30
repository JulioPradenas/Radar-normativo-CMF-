SELECT
    norma_id,
    tipo,
    numero,
    fecha,
    titulo,
    pdf_url,
    vigente_fuente,
    needs_ocr,
    content_in_scope,
    snapshot_date
FROM {{ source('radar_cmf_raw', 'raw_normas') }}
