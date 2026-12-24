"""The daily pipeline on Airflow, with DuckDB instead of AWS. It costs nothing to run.

If ONS changed nothing, there are no files to map, so Airflow skips every later step.
"""

import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Param, dag, task

PROJECT = Path(os.environ.get("PROJECT_DIR", "/opt/project"))
WORK = PROJECT / "data" / "airflow"
STATE = WORK / "state.json"
TOOLS = os.environ.get("TOOLS_BIN", "/opt/tools/bin")  # dbt has its own environment: its versions clash

ENV = {
    "PYTHONPATH": str(PROJECT / "src"),
    "DUCKDB_PATH": str(WORK / "local.duckdb"),
    "DUCKDB_MEMORY": "1500MB",
    "DBT_TARGET_PATH": str(WORK / "dbt"),
    "DBT_LOG_PATH": str(WORK / "dbt"),
}


@dag(
    schedule="0 15 * * *",  # after ONS publishes
    start_date=pendulum.datetime(2026, 12, 1, tz="America/Sao_Paulo"),
    catchup=False,
    max_active_runs=1,  # DuckDB accepts one writer
    dagrun_timeout=timedelta(hours=1),
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1), "retry_exponential_backoff": True},
    params={
        "months": Param(
            ["2026_10", "2026_11", "2026_12"],
            type="array",
            items={"type": "string", "pattern": r"^\d{4}_\d{2}$"},
            description="Months to keep up to date. Add older ones to load history.",
        )
    },
    tags=["curtailment", "local"],
    doc_md=__doc__,
)
def curtailment_local():
    @task
    def find_changes(params: dict) -> list[dict]:
        from local_files import changed_files, read_state

        return changed_files(params["months"], read_state(STATE))

    @task(max_active_tis_per_dagrun=2)
    def download_file(file: dict) -> str:
        from local_files import fetch

        return fetch(file, WORK / "ons")

    @task
    def record_versions(files: list[dict]) -> None:
        from local_files import record

        record(files, STATE)

    def command(task_id: str, line: str) -> BashOperator:
        return BashOperator(task_id=task_id, bash_command=line, env=ENV, append_env=True, cwd=str(PROJECT))

    folder = WORK / "ons"
    load = command(
        "load_sources",
        f"{TOOLS}/python scripts/local_silver.py --current {folder} --previous {folder} --out $DUCKDB_PATH",
    )
    build = command("build_and_test", f"{TOOLS}/dbt build --project-dir dbt --profiles-dir dbt")
    export = command(
        "export_summary",
        f"{TOOLS}/python dbt/export.py --duckdb $DUCKDB_PATH --out site/data/summary.json",
    )

    files = find_changes()
    download_file.expand(file=files) >> load >> build >> export >> record_versions(files)


curtailment_local()
