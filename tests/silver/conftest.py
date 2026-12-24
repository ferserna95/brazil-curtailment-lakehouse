import os

import pytest

pytest.importorskip("pyspark", reason="Spark tests run in the Glue image or in CI")

from pyspark.sql import SparkSession  # noqa: E402


@pytest.fixture(scope="session")
def spark():
    builder = (
        SparkSession.builder.master("local[2]")
        .appName("tests")
        .config("spark.ui.enabled", "false")
        .config("spark.eventLog.enabled", "false")
        .config(
            "spark.sql.extensions",
            "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        )
        .config("spark.sql.catalogImplementation", "in-memory")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
    )
    # The Glue image already has Iceberg. Elsewhere this downloads it.
    if package := os.environ.get("ICEBERG_PACKAGE"):
        builder = builder.config("spark.jars.packages", package)
    session = builder.getOrCreate()
    yield session
    session.stop()
