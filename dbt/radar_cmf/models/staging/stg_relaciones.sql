SELECT
    source_id,
    target_id,
    relation_type,
    target_fecha,
    snapshot_date
FROM {{ source('radar_cmf_raw', 'raw_relaciones') }}
