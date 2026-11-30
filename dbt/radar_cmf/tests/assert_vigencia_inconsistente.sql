{{ config(severity='warn') }}

-- Hallazgo de la fuente: la columna de vigencia contradice las aristas de derogación.
SELECT *
FROM {{ ref('mart_vigencia') }}
WHERE inconsistente
