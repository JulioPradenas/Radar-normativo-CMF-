SELECT
    chunk_id,
    norma_id,
    section_label,
    ordinal,
    page_start,
    text
FROM {{ source('radar_cmf_raw', 'raw_chunks') }}
