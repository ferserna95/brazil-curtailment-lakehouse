from datetime import datetime

from pyspark.sql.types import DoubleType, StringType, StructField, StructType, TimestampType

from silver.config import DATASETS

WIND = DATASETS["restricao_coff_eolica_tm"]
KEY = "bronze/restricao_coff_eolica_tm/X_2024_10/etag=a/X_2024_10.parquet"
NOON = datetime(2024, 10, 5, 12, 0)


def bronze(spark, *rows):
    """Bronze rows with sensible defaults; each argument overrides some ONS columns."""

    def kind(name):
        if name == "din_instante":
            return TimestampType()
        return DoubleType() if name.startswith(("val_", "num_")) else StringType()

    names = [*WIND.columns, "bronze_key"]
    schema = StructType([StructField(n, kind(n)) for n in names])
    defaults = {"id_ons": "P1", "din_instante": NOON, "val_geracao": 10.0, "bronze_key": KEY}
    return spark.createDataFrame([tuple((defaults | r).get(n) for n in names) for r in rows], schema)
