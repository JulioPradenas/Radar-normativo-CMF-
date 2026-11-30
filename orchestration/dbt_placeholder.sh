#!/bin/sh
echo "dbt no está en PATH. Instálalo con: uv tool install dbt-core --with dbt-bigquery" >&2
exit 127
