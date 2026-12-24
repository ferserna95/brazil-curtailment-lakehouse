# Gold: star schema

| Table | One row per |
|---|---|
| `fact_curtailment_halfhour` | plant and half-hour |
| `fact_curtailment_daily` | plant version and day |
| `fact_data_revision` | plant and month: the 2026-12-22 version against the current one |
| `dim_plant` | plant and operator period (SCD type 2) |
| `dim_date`, `dim_time`, `dim_location`, `dim_restriction_reason` | day, half-hour of the day, state, reason and origin |

Decisions:
- **Full rebuild.** ONS can rewrite any month, and a complete run reads about 0.3 GB (USD 0.0025 in December 2026).
- **History only for the operator.** Name changes are spelling fixes, so all versions show the latest name.
- **Two engines.** The same models run on DuckDB (local and CI) and on Athena. `macros/portable.sql` holds the
  only differences.

Run it locally: build the sources with `scripts/local_silver.py`, set `DUCKDB_PATH`, then run
`dbt build --profiles-dir .` in this folder. For Athena set `LAKE_BUCKET` and add `--target athena`.
