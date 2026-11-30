{{ config(severity='warn') }}

-- Hallazgo de la fuente: aristas declaradas solo por uno de los dos lados de la tabla CMF.
SELECT *
FROM {{ ref('mart_grafo_normas') }}
WHERE NOT (declared_in_source AND declared_in_target)
