# Panel de cadencia histórica

Reemplaza el gancho “6 NCG en un mes” con conteos reales de la tabla CMF. Sin Streamlit ni hosting de pago: Markdown en `reports/` y `GET /cadencia`.

- NCG por año (todas las filas `tipo=NCG` del último snapshot local).
- Mes con más NCG (año-mes) y su conteo.
- Media anual en la ventana 2019–año del snapshot.
- Sin BigQuery: se lee el HTML de `data/snapshots`.
