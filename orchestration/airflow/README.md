# The same pipeline on Airflow

A local version of the daily run: Airflow instead of Step Functions, and DuckDB instead of S3, Glue and Athena.
It uses the real ONS files and the same dbt models, and it needs no AWS account. Production does not use it:
[ADR 0004](../../docs/adr/0004-step-functions.md) and [ADR 0007](../../docs/adr/0007-airflow-version.md) say why.

```mermaid
flowchart LR
    F["find_changes"] --> D["download_file<br/>one task per file"] --> L["load_sources"]
    L --> B["build_and_test<br/>dbt"] --> E["export_summary"] --> R["record_versions"]
```

Requires Docker with about 4 GB of memory. From this folder:

```powershell
docker compose up --build    # then open http://localhost:8080
```

Turn on `curtailment_local`, or trigger it with other months to load history. The result goes to
`site/data/summary.json`: run `python scripts/serve.py` to see it in the dashboard. `docker compose down` stops it.

| | Production, Step Functions | Here, Airflow |
|---|---|---|
| Nothing new | A choice state ends the run | No files to map, so later tasks are skipped |
| Files in parallel | One Lambda goes through them | Dynamic task mapping, two at a time |
| Load history | Manifests and state files in S3 | The `months` parameter |
| A step fails | The version is not recorded, and the next run repeats it | The same rule |
| Spend check before a load | Yes | Not needed |
