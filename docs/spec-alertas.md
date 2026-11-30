# Alertas semanales

Diff entre snapshots locales de la tabla CMF. Sin email ni APIs de pago: Markdown en `reports/` y `GET /alertas`.

- Normas nuevas (id que no estaba en el snapshot anterior).
- Normas que pasan de vigente a no vigente.
- Relaciones `modifica`/`deroga` nuevas.
- Si hay un solo snapshot: normas con `fecha` en los últimos 7 días respecto de la fecha del snapshot.
- Job Dagster `weekly_alerts` los lunes 08:00 America/Santiago, fuera del ingest diario.
