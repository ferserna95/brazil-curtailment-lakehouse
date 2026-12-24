"""End to end against real Iceberg tables. Needs the Iceberg jar, which the Glue image has."""

import json
from datetime import datetime

import pytest

pytest.importorskip("pyspark")

from silver_support import bronze  # noqa: E402

from silver.job import run  # noqa: E402
from silver.transform import QualityError  # noqa: E402

DATASET = "restricao_coff_eolica_tm"


@pytest.fixture
def lake(spark, tmp_path):
    try:
        spark._jvm.java.lang.Class.forName(
            "org.apache.iceberg.spark.SparkCatalog",
            True,
            spark._jvm.java.lang.Thread.currentThread().getContextClassLoader(),
        )
    except Exception:
        pytest.skip("Iceberg is not on the classpath")
    name = f"t{abs(hash(str(tmp_path)))}"
    spark.conf.set(f"spark.sql.catalog.{name}", "org.apache.iceberg.spark.SparkCatalog")
    spark.conf.set(f"spark.sql.catalog.{name}.type", "hadoop")
    spark.conf.set(f"spark.sql.catalog.{name}.warehouse", str(tmp_path / "warehouse"))
    return tmp_path, f"{name}.silver"


def publish(spark, root, month, etag, rows, without=()):
    """What the ingestion does: store a new version and point the manifest to it."""
    name = f"X_{month}.parquet"
    key = f"bronze/{DATASET}/X_{month}/etag={etag}/{name}"
    # Spark writes a folder; ONS publishes a single file.
    folder = root / "tmp" / month / etag
    bronze(spark, *rows).drop("bronze_key", *without).coalesce(1).write.parquet(str(folder))
    (root / key).parent.mkdir(parents=True)
    next(folder.glob("part-*.parquet")).rename(root / key)
    manifest = root / f"bronze/_manifest/{DATASET}.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    current = json.loads(manifest.read_text()) if manifest.exists() else {}
    manifest.write_text(json.dumps(current | {name: key}))


def with_one_bad_row(day):
    """200 good rows and one impossible reading, which stays under the 1% limit."""
    good = [{"id_ons": f"G{i:03}", "din_instante": day, "val_geracao": 1.0} for i in range(200)]
    return [*good, {"id_ons": "BAD", "din_instante": day, "val_geracao": 9999.0}]


def table(spark, database, name="curtailment_halfhour"):
    rows = spark.table(f"{database}.{name}").collect()
    return sorted((r.reference_month.month, r.plant_id, r.generation_mw) for r in rows)


def test_reload_replaces_the_month_and_nothing_else(spark, lake):
    root, database = lake
    october, november = datetime(2024, 10, 5), datetime(2024, 11, 5)
    publish(
        spark,
        root,
        "2024_10",
        "a",
        [
            {"id_ons": "P1", "din_instante": october, "val_geracao": 1.0},
            {"id_ons": "DROPPED", "din_instante": october, "val_geracao": 5.0},
        ],
    )
    publish(spark, root, "2024_11", "a", [{"id_ons": "P1", "din_instante": november, "val_geracao": 3.0}])
    assert run(spark, str(root), database, [DATASET], 12)[0]["files"] == 2

    assert run(spark, str(root), database, [DATASET], 12)[0]["files"] == 0

    publish(spark, root, "2024_10", "b", [{"id_ons": "P1", "din_instante": october, "val_geracao": 2.0}])
    assert run(spark, str(root), database, [DATASET], 12)[0]["files"] == 1

    # The revised value is in, the row ONS removed is gone, and November is untouched.
    assert table(spark, database) == [(10, "P1", 2.0), (11, "P1", 3.0)]
    # The audit keeps both versions of October.
    assert spark.table(f"{database}.load_audit").count() == 3

    # A crash after the write but before the state is saved: the repeated load changes nothing.
    (root / f"silver/_state/{DATASET}.json").unlink()
    assert run(spark, str(root), database, [DATASET], 12)[0]["files"] == 2
    assert table(spark, database) == [(10, "P1", 2.0), (11, "P1", 3.0)]
    assert spark.table(f"{database}.load_audit").count() == 3


def test_a_bad_file_writes_nothing(spark, lake):
    root, database = lake
    day = datetime(2024, 10, 5)
    publish(spark, root, "2024_10", "a", [{"din_instante": day, "val_geracao": 9999.0}])

    with pytest.raises(QualityError):
        run(spark, str(root), database, [DATASET], 12)

    assert not spark.catalog.tableExists(f"{database}.curtailment_halfhour")
    assert not (root / f"silver/_state/{DATASET}.json").exists()


def test_quarantine_is_replaced_by_month(spark, lake):
    root, database = lake
    october, november = datetime(2024, 10, 5), datetime(2024, 11, 5)
    publish(spark, root, "2024_10", "a", with_one_bad_row(october))
    publish(spark, root, "2024_11", "a", with_one_bad_row(november))
    run(spark, str(root), database, [DATASET], 12)

    publish(spark, root, "2024_10", "b", with_one_bad_row(october)[:-1])  # ONS fixed it
    run(spark, str(root), database, [DATASET], 12)

    assert [r.reference_month.month for r in spark.table(f"{database}.quarantine").collect()] == [11]


def test_one_load_accepts_files_from_before_and_after_the_new_schema(spark, lake):
    root, database = lake
    final = "val_geracaonaorealizadaapuradafinal"
    october, november = datetime(2024, 10, 5), datetime(2024, 11, 5)
    publish(spark, root, "2024_10", "a", [{"din_instante": october, final: 7.0}], without=[final])
    publish(spark, root, "2024_11", "a", [{"din_instante": november, final: 8.0}])

    run(spark, str(root), database, [DATASET], 12)

    rows = spark.table(f"{database}.curtailment_halfhour").collect()
    assert {r.reference_month.month: r.final_curtailed_mw for r in rows} == {10: None, 11: 8.0}


def test_old_table_versions_are_deleted_but_not_the_data(spark, lake):
    root, database = lake
    october = datetime(2024, 10, 5)
    for etag, value in (("a", 1.0), ("b", 2.0)):
        publish(spark, root, "2024_10", etag, [{"din_instante": october, "val_geracao": value}])
        run(spark, str(root), database, [DATASET], 12, keep_days=0)

    assert spark.table(f"{database}.curtailment_halfhour.snapshots").count() == 1
    assert table(spark, database) == [(10, "P1", 2.0)]
    data = root / "warehouse/silver/curtailment_halfhour/data"
    assert len(list(data.rglob("*.parquet"))) == 1
