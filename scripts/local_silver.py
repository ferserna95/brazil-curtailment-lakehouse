"""Build a DuckDB file with the sources that dbt reads, from ONS files on disk. No AWS.

    python scripts/local_silver.py --download 2024_04,2024_10 --current DIR --previous DIR --out local.duckdb

Each folder holds one subfolder per ONS dataset. ONS keeps only its current version, so CI uses the same
files as current and previous. It repeats the renaming of the silver job, not its checks.
"""

import argparse
from pathlib import Path

import duckdb

from ingestion.handler import download
from ingestion.source import list_files
from silver.config import DATASETS

GROUP_LEVEL = [d for d in DATASETS.values() if d.table == "curtailment_halfhour"]
TEXT = ("id_", "nom_", "ceg", "cod_")


def fetch(folder: Path, months: list[str]) -> None:
    for d in GROUP_LEVEL:
        (folder / d.name).mkdir(parents=True, exist_ok=True)
        for file in list_files(d.name):
            if file.name[-15:-8] in months and not download(file, str(folder / d.name / file.name)):
                raise RuntimeError(f"{file.name} changed during the download: run again")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--download", default="", help="months as YYYY_MM, separated by commas")
    args = parser.parse_args()
    if args.download:
        fetch(args.current, args.download.split(","))

    db = duckdb.connect(args.out)
    db.execute("SET memory_limit = '1500MB'; SET preserve_insertion_order = false")
    db.execute("CREATE SCHEMA IF NOT EXISTS br_curtailment_silver")
    db.execute("CREATE SCHEMA IF NOT EXISTS br_curtailment_ons_20261222")

    parts = []
    for d in GROUP_LEVEL:
        columns = ", ".join(
            f"nullif(trim({old}), '') AS {new}" if old.startswith(TEXT) else f"{old} AS {new}"
            for old, new in d.columns.items()
        )
        files = (args.current / d.name / "*.parquet").as_posix()
        parts.append(
            f"SELECT '{d.source}' AS source, "
            f"CAST(date_trunc('month', din_instante) AS DATE) AS reference_month, "
            f"{columns} FROM read_parquet('{files}')"
        )
        old_files = (args.previous / d.name / "*.parquet").as_posix()
        db.execute(
            f"CREATE OR REPLACE TABLE br_curtailment_ons_20261222.{d.source} AS "
            f"SELECT * FROM read_parquet('{old_files}')"
        )
    db.execute(
        "CREATE OR REPLACE TABLE br_curtailment_silver.curtailment_halfhour AS " + " UNION ALL ".join(parts)
    )
    print(
        db.sql(
            "SELECT source, count(*) AS n FROM br_curtailment_silver.curtailment_halfhour GROUP BY 1"
        ).fetchall()
    )


if __name__ == "__main__":
    main()
