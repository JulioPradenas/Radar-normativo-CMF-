SELECT
    obligacion_id,
    norma_id,
    section_label,
    sujeto,
    deber,
    plazo
FROM {{ source('radar_cmf_raw', 'raw_obligaciones') }}
