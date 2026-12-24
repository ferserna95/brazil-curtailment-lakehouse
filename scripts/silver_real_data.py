"""Run the silver job on real ONS files, without AWS, and reconcile the result with the source.

python scripts/silver_real_data.py --months 2024_10,2023_03     (or: --months all)
"""

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
from pyspark.sql import SparkSession

from ingestion.handler import download
from ingestion.plan import bronze_key
from ingestion.source import list_files
from silver.config import DATASETS
from silver.job import run


def fetch(root: Path, months: str) -> dict[str, int]:
    """Download the files in the bronze layout. Return the rows of each one, read without Spark."""
    rows, jobs = {}, []
    for dataset in DATASETS:
        files = [f for f in list_files(dataset) if months == "all" or f.name[-15:-8] in months.split(",")]
        manifest = root / f"bronze/_manifest/{dataset}.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({f.name: bronze_key(f) for f in files}))
        jobs += files

    def get(file):
        path = root / bronze_key(file)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not download(file, str(path)):
            raise RuntimeError(f"{file.name} changed during the download: run again")
        return bronze_key(file), pq.ParquetFile(path).metadata.num_rows

    with ThreadPoolExecutor(8) as pool:
        rows.update(pool.map(get, jobs))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--months", required=True)
    parser.add_argument("--root", default="lake")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    started = time.time()
    expected = fetch(root, args.months)
    print(f"downloaded {len(expected)} files in {time.time() - started:.0f} s", flush=True)

    spark = (
        SparkSession.builder.master("local[*]")
        .config("spark.jars.packages", os.environ["ICEBERG_PACKAGE"])
        .config("spark.driver.memory", os.environ.get("DRIVER_MEMORY", "4g"))
        .config("spark.ui.enabled", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.legacy.parquet.nanosAsLong", "true")
        .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .config("spark.sql.catalog.lake", "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.lake.type", "hadoop")
        .config("spark.sql.catalog.lake.warehouse", str(root / "warehouse"))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    print(f"cores {os.cpu_count()}, spark ready after {time.time() - started:.0f} s", flush=True)

    first = run(spark, str(root), "lake.silver", list(DATASETS), 12)
    second = run(spark, str(root), "lake.silver", list(DATASETS), 12)
    seconds, total = sum(r["seconds"] for r in first), sum(r["rows"] for r in first)
    print(f"loaded {total} rows in {seconds:.0f} s", flush=True)

    audit = spark.table("lake.silver.load_audit").orderBy("dataset", "reference_month").collect()
    for r in audit:
        if r.rows_duplicated or r.rows_quarantined:
            print("audit", r.dataset, r.reference_month, r.rows_read, r.rows_duplicated, r.rows_quarantined)
    spark.sql(
        "SELECT dataset, reason, count(*) AS n FROM lake.silver.quarantine GROUP BY ALL ORDER BY ALL"
    ).show(truncate=False)
    spark.sql("""
        SELECT source, year(reference_month) AS year, round(sum(curtailed_mw) / 2000, 1) AS gwh,
               round(sum(final_curtailed_mw) / 2000, 1) AS final_gwh
        FROM lake.silver.curtailment_halfhour GROUP BY ALL ORDER BY ALL
    """).show(50)

    tables = {d.table for d in DATASETS.values()}
    stored = sum(spark.table(f"lake.silver.{t}").count() for t in tables)
    size = sum(
        spark.sql(f"SELECT sum(file_size_in_bytes) AS b FROM lake.silver.{t}.files").first().b for t in tables
    )
    print(f"silver: {stored} rows, {size / 1e9:.2f} GB")

    assert {r.bronze_key: r.rows_read for r in audit} == expected, "rows read differ from the source files"
    assert all(r.rows_read == r.rows_loaded + r.rows_duplicated + r.rows_quarantined for r in audit)
    assert stored == sum(r.rows_loaded for r in audit), "stored rows differ from the audit"
    assert sum(r["files"] for r in second) == 0, "the second run loaded files again"
    print("RECONCILED")


if __name__ == "__main__":
    main()
