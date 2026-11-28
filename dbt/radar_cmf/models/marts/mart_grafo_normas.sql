-- Aristas canónicas en dirección "emisor -> afectada". Cada relación puede estar declarada
-- en la fila de la norma emisora ('modifica'/'deroga') o en la de la afectada ('modificada_por'/'derogada_por').
WITH declared AS (
    SELECT
        source_id AS from_id,
        target_id AS to_id,
        'modifica' AS edge_type,
        'source' AS side
    FROM {{ ref('stg_relaciones') }}
    WHERE relation_type = 'modifica'

    UNION ALL

    SELECT
        target_id AS from_id,
        source_id AS to_id,
        'modifica' AS edge_type,
        'target' AS side
    FROM {{ ref('stg_relaciones') }}
    WHERE relation_type = 'modificada_por'

    UNION ALL

    SELECT
        source_id AS from_id,
        target_id AS to_id,
        'deroga' AS edge_type,
        'source' AS side
    FROM {{ ref('stg_relaciones') }}
    WHERE relation_type = 'deroga'

    UNION ALL

    SELECT
        target_id AS from_id,
        source_id AS to_id,
        'deroga' AS edge_type,
        'target' AS side
    FROM {{ ref('stg_relaciones') }}
    WHERE relation_type = 'derogada_por'
)

SELECT
    from_id,
    to_id,
    edge_type,
    LOGICAL_OR(side = 'source') AS declared_in_source,
    LOGICAL_OR(side = 'target') AS declared_in_target
FROM declared
GROUP BY from_id, to_id, edge_type
