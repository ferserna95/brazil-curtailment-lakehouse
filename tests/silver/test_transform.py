from datetime import date, datetime
from types import SimpleNamespace

import pytest

pytest.importorskip("pyspark")

from silver_support import NOON, WIND, bronze  # noqa: E402

from silver.job import pending_files  # noqa: E402
from silver.transform import (  # noqa: E402
    QualityError,
    audit,
    check,
    classify,
    quarantined_rows,
    standardize,
    unknown_columns,
    valid_rows,
)


def statuses(spark, *rows):
    return sorted(r.status for r in classify(standardize(bronze(spark, *rows), WIND), WIND).collect())


def test_columns_are_renamed_trimmed_and_typed(spark):
    row = standardize(bronze(spark, {"nom_usina": " Araripe  ", "cod_razaorestricao": "  "}), WIND).first()

    assert (row.source, row.reference_month) == ("wind", date(2024, 10, 1))
    assert (row.plant_name, row.reason_code) == ("Araripe", None)
    assert row.measured_at == NOON  # wall-clock time is not shifted


def test_a_missing_column_stops_the_load(spark):
    with pytest.raises(QualityError, match="val_geracao"):
        standardize(bronze(spark, {}).drop("val_geracao"), WIND)


def test_a_renamed_column_is_read_with_either_name(spark):
    raw = bronze(spark, {"val_geracaoreferencia": 12.0})
    older = raw.withColumnRenamed("val_geracaoreferencia", "val_geracaoestimada")

    assert [standardize(df, WIND).first().reference_mw for df in (raw, older)] == [12.0, 12.0]


def test_columns_that_are_not_loaded_are_reported(spark):
    raw = bronze(spark, {}).withColumnRenamed("val_geracaoreferencia", "val_geracaoestimada")
    assert unknown_columns(raw.selectExpr("*", "1 AS val_new"), WIND) == ["val_new"]


def test_row_status(spark):
    cases = {
        "missing time": ({"din_instante": None}, "missing_key"),
        "next month": ({"din_instante": datetime(2024, 11, 1)}, "outside_file_month"),
        "ten past": ({"din_instante": datetime(2024, 10, 5, 12, 10)}, "off_half_hour"),
        "too much": ({"val_geracao": 5378.3}, "impossible_generation"),
        "idle use": ({"val_geracao": -0.9}, "valid"),  # plants consume a little when idle
        "no reading": ({"val_geracao": None}, "valid"),
        "last slot": ({"din_instante": datetime(2024, 10, 31, 23, 30)}, "valid"),
    }
    rows = [{"id_ons": name, **override} for name, (override, _) in cases.items()] + [{"id_ons": " "}]
    result = classify(standardize(bronze(spark, *rows), WIND), WIND).collect()

    expected = {name: status for name, (_, status) in cases.items()} | {None: "missing_key"}
    assert {r.plant_id: r.status for r in result} == expected


def test_identical_copies_keep_one_row(spark):
    assert statuses(spark, {}, {}, {}) == ["duplicate", "duplicate", "valid"]


def test_conflicting_copies_are_all_quarantined(spark):
    rows = ({"val_geracao": 1.0}, {"val_geracao": 1.0}, {"val_geracao": 2.0})
    assert statuses(spark, *rows) == ["conflicting_duplicate"] * 3


def test_every_row_read_is_accounted_for(spark):
    rows = (
        {"val_geracaonaorealizadaapurada": 8.0},
        {"val_geracaonaorealizadaapurada": 8.0},
        {"id_ons": "P2", "val_geracao": 9999.0, "val_geracaonaorealizadaapurada": 50.0},
    )
    classified = classify(standardize(bronze(spark, *rows), WIND), WIND)
    result = audit(classified, WIND).first()

    assert (result.rows_read, result.rows_loaded) == (3, 1)
    assert (result.rows_duplicated, result.rows_quarantined) == (1, 1)
    assert result.curtailed_mwh == 4.0  # 8 MW for half an hour, counted once
    assert valid_rows(classified).count() == 1
    bad = quarantined_rows(classified, WIND).first()
    assert bad.reason == "impossible_generation"
    assert '"plant_id":"P2"' in bad.record


@pytest.mark.parametrize(("bad", "stops"), [(10, False), (11, True)])
def test_more_than_one_percent_invalid_stops_the_load(bad, stops):
    rows = [SimpleNamespace(bronze_key="k", rows_read=1000, rows_quarantined=bad)]
    if stops:
        with pytest.raises(QualityError, match="11 of 1000"):
            check(rows)
    else:
        check(rows)


def test_only_new_or_changed_files_are_pending():
    manifest = {"a_2024_02": "k2-new", "a_2024_01": "k1", "a_2024_03": "k3"}
    assert pending_files(manifest, {"a_2024_01": "k1", "a_2024_02": "k2-old"}) == ["k2-new", "k3"]
