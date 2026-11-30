# Texto consolidado por artículo

Reúne los chunks `(parte n)` de una misma sección en un solo texto. No es consolidación jurídica (vigencia sigue a nivel de norma): solo deshace el recorte de 1.500 caracteres.

- Clave: `(norma_id, sección sin sufijo " (parte n)")`.
- Las ventanas se pegan quitando el overlap de 200 caracteres.
- `radar consolidado --norma-id ley_21521 --articulo "Artículo 19"` y `GET /consolidado`.
- Corpus local (`data/pdfs` + `data/leyes`); sin BigQuery.
