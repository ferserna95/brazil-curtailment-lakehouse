"""Bronze to silver: DataFrame in, DataFrame out. No storage access."""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql.types import LongType, StringType

from silver.config import Dataset

KEY = ["reference_month", "plant_id", "measured_at"]
LINEAGE = ["source", "reference_month", "bronze_key"]
MAX_QUARANTINE_RATIO = 0.01


class QualityError(Exception):
    """Too many invalid rows in one file: nothing is written."""


def standardize(raw: DataFrame, dataset: Dataset) -> DataFrame:
    """Rename, trim and type the columns. Expects a `bronze_key` column."""
    missing = sorted(set(dataset.columns) - set(raw.columns))
    if missing:
        raise QualityError(f"{dataset.name}: missing columns {missing}")

    def convert(old: str, new: str):
        kind = raw.schema[old].dataType
        column = F.col(old)
        if new == "measured_at":
            # ONS writes nanoseconds, which Spark exposes as a long. Times are Brasilia wall-clock time.
            column = F.timestamp_micros(F.expr(f"{old} div 1000")) if isinstance(kind, LongType) else column
            column = column.cast("timestamp_ntz")
        elif isinstance(kind, StringType):
            column = F.nullif(F.trim(column), F.lit(""))
        return column.alias(new)

    # The month comes from the file name, because a file is the unit ONS replaces.
    month = F.regexp_extract("bronze_key", r"_(\d{4}_\d{2})\.parquet$", 1)
    return raw.select(
        F.lit(dataset.source).alias("source"),
        F.to_date(month, "yyyy_MM").alias("reference_month"),
        "bronze_key",
        *[convert(old, new) for old, new in dataset.columns.items()],
    )


def classify(rows: DataFrame, dataset: Dataset) -> DataFrame:
    """Add `status`: valid, duplicate (identical copy) or the reason for quarantine.

    Repeated keys are rare. Finding them first with a narrow aggregation avoids sorting every column of
    every row, which is what a window over the whole month would do.
    """
    values = [c for c in rows.columns if c not in LINEAGE]
    hashed = rows.withColumn("_hash", F.xxhash64(*values))
    repeated_keys = (
        hashed.groupBy(*KEY)
        .agg(F.count("*").alias("_copies"), (F.min("_hash") != F.max("_hash")).alias("_conflict"))
        .where("_copies > 1")
        .drop("_copies")
    )
    joined = hashed.join(F.broadcast(repeated_keys), KEY, "left").select(*hashed.columns, "_conflict")

    copy = F.row_number().over(Window.partitionBy(*KEY).orderBy("_hash"))
    unique = joined.where("_conflict is null").withColumn("_copy", F.lit(1))
    repeated = joined.where("_conflict is not null").withColumn("_copy", copy)

    return (
        unique.unionByName(repeated)
        .withColumn(
            "status",
            F.when(F.col("plant_id").isNull() | F.col("measured_at").isNull(), "missing_key")
            .when(F.trunc("measured_at", "month") != F.col("reference_month"), "outside_file_month")
            .when(F.minute("measured_at") % 30 != 0, "off_half_hour")
            .when(F.col("generation_mw") > dataset.max_generation_mw, "impossible_generation")
            .when(F.col("_conflict"), "conflicting_duplicate")
            .when(F.col("_copy") > 1, "duplicate")
            .otherwise("valid"),
        )
        .drop("_hash", "_conflict", "_copy")
    )


def audit(classified: DataFrame, dataset: Dataset) -> DataFrame:
    """One row per file version. Comparing versions shows how ONS revised a month."""
    valid = F.col("status") == "valid"
    energy = F.col("curtailed_mw") if "curtailed_mw" in classified.columns else F.lit(None).cast("double")
    return classified.groupBy("bronze_key", "reference_month").agg(
        F.lit(dataset.name).alias("dataset"),
        F.count("*").alias("rows_read"),
        F.count_if(valid).alias("rows_loaded"),
        F.count_if(F.col("status") == "duplicate").alias("rows_duplicated"),
        F.count_if(~F.col("status").isin("valid", "duplicate")).alias("rows_quarantined"),
        # Average MW over half an hour, so MWh = MW / 2.
        (F.sum(F.when(valid, energy)) / 2).alias("curtailed_mwh"),
    )


def check(audit_rows: list) -> None:
    bad = [
        f"{r.bronze_key}: {r.rows_quarantined} of {r.rows_read}"
        for r in audit_rows
        if r.rows_quarantined > MAX_QUARANTINE_RATIO * r.rows_read
    ]
    if bad:
        raise QualityError("Too many invalid rows: " + "; ".join(bad))


def valid_rows(classified: DataFrame) -> DataFrame:
    return classified.where("status = 'valid'").drop("status")


def quarantined_rows(classified: DataFrame, dataset: Dataset) -> DataFrame:
    values = [c for c in classified.columns if c not in [*LINEAGE, "status"]]
    return classified.where("status not in ('valid', 'duplicate')").select(
        F.lit(dataset.name).alias("dataset"),
        "reference_month",
        "bronze_key",
        F.col("status").alias("reason"),
        F.to_json(F.struct(*values)).alias("record"),
    )
