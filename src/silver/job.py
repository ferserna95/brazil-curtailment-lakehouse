"""Glue job: load the bronze files that changed since the last run into Iceberg.

A run replaces whole months. ONS republishes a month as a complete file, so an overwrite also removes
rows that ONS dropped, which a MERGE on the key would keep. Running a month twice gives the same table.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime, timedelta

from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from silver.config import DATASETS, Dataset
from silver.storage import JsonStore
from silver.transform import (
    audit,
    check,
    classify,
    quarantined_rows,
    standardize,
    unknown_columns,
    valid_rows,
)

TABLE_PROPERTIES = {
    "format-version": "2",  # Athena cannot read v3
    "write.parquet.compression-codec": "zstd",
    "history.expire.max-snapshot-age-ms": str(7 * 24 * 3600 * 1000),
}


def pending_files(manifest: dict[str, str], state: dict[str, str]) -> list[str]:
    """Bronze keys that are current in ONS and not loaded yet, oldest month first."""
    return [key for name, key in sorted(manifest.items()) if state.get(name) != key]


def write(df: DataFrame, table: str, partitions: list[str], replace) -> None:
    """Atomically replace the rows that match a condition, creating the table if needed.

    Iceberg replaces whole files here, so the condition must select complete partitions.
    """
    if df.sparkSession.catalog.tableExists(table):
        df.writeTo(table).overwrite(replace)
        return
    create(df, table, partitions)


def create(df: DataFrame, table: str, partitions: list[str]) -> None:
    writer = df.writeTo(table).using("iceberg")
    for name, value in TABLE_PROPERTIES.items():
        writer = writer.tableProperty(name, value)
    if partitions:
        writer = writer.partitionedBy(*[F.col(p) for p in partitions])
    writer.create()


def write_audit(df: DataFrame, table: str, keys: list[str]) -> None:
    """Keep one row per file version, also when a crashed load is repeated."""
    if not df.sparkSession.catalog.tableExists(table):
        create(df, table, [])
        return
    values = ", ".join(f"'{key}'" for key in keys)
    df.sparkSession.sql(f"DELETE FROM {table} WHERE bronze_key IN ({values})")
    df.writeTo(table).append()


def load(spark: SparkSession, root: str, database: str, dataset: Dataset, keys: list[str]) -> list:
    raw = (
        spark.read.option("mergeSchema", True)
        .parquet(*[f"{root}/{key}" for key in keys])
        .withColumn("bronze_key", F.regexp_extract("_metadata.file_path", r"(bronze/.*)$", 1))
    )
    print(json.dumps({"dataset": dataset.name, "not_loaded": unknown_columns(raw, dataset)}), flush=True)
    classified = classify(standardize(raw, dataset), dataset).persist(StorageLevel.DISK_ONLY)
    try:
        summary = audit(classified, dataset)
        rows = summary.collect()
        check(rows)  # before any write

        months = [r.reference_month for r in rows]
        same_months = F.col("reference_month").isin(months)
        write(
            quarantined_rows(classified, dataset),
            f"{database}.quarantine",
            ["dataset", "reference_month"],
            (F.col("dataset") == dataset.name) & same_months,
        )
        write(
            valid_rows(classified),
            f"{database}.{dataset.table}",
            ["source", "reference_month"],
            (F.col("source") == dataset.source) & same_months,
        )
        write_audit(summary.withColumn("loaded_at", F.current_timestamp()), f"{database}.load_audit", keys)
        return rows
    finally:
        classified.unpersist()


def expire_snapshots(spark: SparkSession, database: str, keep_days: int) -> None:
    """Delete the files that only old table versions use. Every reload leaves the replaced month behind."""
    catalog, schema = database.split(".")
    limit = datetime.now(UTC) - timedelta(days=keep_days)
    for table in sorted({d.table for d in DATASETS.values()} | {"quarantine", "load_audit"}):
        if spark.catalog.tableExists(f"{database}.{table}"):
            spark.sql(
                f"CALL {catalog}.system.expire_snapshots(table => '{schema}.{table}', "
                f"older_than => TIMESTAMP '{limit:%Y-%m-%d %H:%M:%S.%f}+00:00', retain_last => 1)"
            )


def run(
    spark: SparkSession, root: str, database: str, datasets: list[str], batch: int, keep_days: int = 7
) -> list[dict]:
    store = JsonStore(root)
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {database}")
    results = []
    for name in datasets:
        manifest = store.read(f"bronze/_manifest/{name}.json")
        if not manifest:
            raise RuntimeError(f"No bronze manifest for {name}")
        state_key = f"silver/_state/{name}.json"
        state = store.read(state_key)
        keys = pending_files(manifest, state)
        started, read, quarantined = time.time(), 0, 0
        for start in range(0, len(keys), batch):
            part = keys[start : start + batch]
            rows = load(spark, root, database, DATASETS[name], part)
            read += sum(r.rows_read for r in rows)
            quarantined += sum(r.rows_quarantined for r in rows)
            # After the commit: a crash in between only means loading the same months again.
            state |= {key.rsplit("/", 1)[-1]: key for key in part}
            store.write(state_key, state)
        results.append(
            {
                "dataset": name,
                "files": len(keys),
                "rows": read,
                "quarantined": quarantined,
                "seconds": round(time.time() - started, 1),
            }
        )
        print(json.dumps(results[-1]), flush=True)
    if any(r["files"] for r in results):
        expire_snapshots(spark, database, keep_days)
    return results


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lake-root", required=True, help="s3://bucket or a local folder")
    parser.add_argument("--database", required=True, help="catalog.database")
    parser.add_argument("--datasets", default=",".join(DATASETS))
    parser.add_argument("--batch-months", type=int, default=12)
    args, _ = parser.parse_known_args(argv)  # Glue adds its own arguments

    spark = SparkSession.builder.appName("bronze-to-silver").getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.legacy.parquet.nanosAsLong", "true")
    run(spark, args.lake_root, args.database, args.datasets.split(","), args.batch_months)


if __name__ == "__main__":
    main(sys.argv[1:])
