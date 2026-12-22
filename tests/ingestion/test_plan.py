"""Specification of src/ingestion/plan.py."""

from ingestion.plan import bronze_key, build_plan
from ingestion.source import RemoteFile


def remote(etag, name="DATA_2026_11.parquet", dataset="wind"):
    return RemoteFile(dataset, name, f"https://example.test/{name}", etag, 10)


def test_key_includes_dataset_file_and_version():
    assert bronze_key(remote("abc")) == "bronze/wind/DATA_2026_11/etag=abc/DATA_2026_11.parquet"


def test_new_file_is_downloaded():
    file = remote("abc")

    plan = build_plan([file], set())

    assert plan.downloads == [file]
    assert plan.current == {file.name: bronze_key(file)}


def test_second_run_downloads_nothing():
    file = remote("abc")

    plan = build_plan([file], {bronze_key(file)})

    assert plan.downloads == []
    assert plan.current == {file.name: bronze_key(file)}


def test_revised_file_is_downloaded_again():
    old, new = remote("v1"), remote("v2")

    plan = build_plan([new], {bronze_key(old)})

    assert plan.downloads == [new]
    assert plan.current == {new.name: bronze_key(new)}


def test_return_to_a_stored_version_moves_current_without_downloading():
    first, second = remote("v1"), remote("v2")

    plan = build_plan([first], {bronze_key(first), bronze_key(second)})

    assert plan.downloads == []
    assert plan.current == {first.name: bronze_key(first)}


def test_only_missing_files_are_downloaded():
    stored = remote("a", name="DATA_2026_10.parquet")
    missing = remote("b")

    plan = build_plan([stored, missing], {bronze_key(stored)})

    assert plan.downloads == [missing]
    assert set(plan.current) == {stored.name, missing.name}
