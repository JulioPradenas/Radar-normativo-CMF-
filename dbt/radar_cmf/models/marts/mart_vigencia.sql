WITH derogation_edges AS (
    SELECT
        to_id AS norma_id,
        ARRAY_AGG(DISTINCT from_id ORDER BY from_id) AS derogada_por
    FROM {{ ref('mart_grafo_normas') }}
    WHERE edge_type = 'deroga'
    GROUP BY to_id
)

SELECT
    normas.norma_id,
    normas.vigente_fuente,
    IFNULL(derogation_edges.derogada_por, ARRAY<STRING>[]) AS derogada_por,
    derogation_edges.norma_id IS NULL AS vigente_calculada,
    normas.vigente_fuente != (derogation_edges.norma_id IS NULL) AS inconsistente
FROM {{ ref('stg_normas') }} AS normas
LEFT JOIN derogation_edges
    ON normas.norma_id = derogation_edges.norma_id
