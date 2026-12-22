import io
import json

import pytest

from ingestion import handler
from ingestion.plan import Plan
from ingestion.source import RemoteFile

MANIFEST = "bronze/_manifest/wind.json"
FILE = RemoteFile("wind", "a.parquet", "https://example.test/a.parquet", "new", 3)


class FakeS3:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})
        self.tags = {}

    def get_paginator(self, _):
        objects = self.objects

        class Paginator:
            def paginate(self, Bucket, Prefix):
                return [{"Contents": [{"Key": k} for k in objects if k.startswith(Prefix)]}]

        return Paginator()

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body):
        self.objects[Key] = Body

    def put_object_tagging(self, Bucket, Key, Tagging):
        assert Key in self.objects
        self.tags[Key] = {tag["Key"]: tag["Value"] for tag in Tagging["TagSet"]}

    def upload_file(self, path, bucket, key):
        with open(path, "rb") as source:
            self.objects[key] = source.read()


def write_file(file, path):
    with open(path, "wb") as out:
        out.write(b"abc")
    return True


@pytest.fixture(autouse=True)
def fixed_plan(monkeypatch):
    """The handler is tested apart from the planning logic."""
    monkeypatch.setattr(handler, "bronze_key", lambda file: "bronze/wind/new-key")
    monkeypatch.setattr(
        handler,
        "build_plan",
        lambda remote, stored: Plan([FILE], {FILE.name: "bronze/wind/new-key"}),
    )


def run(s3, time_left=900_000, fetch=write_file):
    return handler.ingest(s3, "bucket", "wind", lambda: time_left, lambda _: [FILE], fetch)


def test_uploads_then_points_the_manifest_to_it():
    s3 = FakeS3()

    result = run(s3)

    assert s3.objects["bronze/wind/new-key"] == b"abc"
    assert json.loads(s3.objects[MANIFEST]) == {"a.parquet": "bronze/wind/new-key"}
    assert (result["downloaded"], result["pending"]) == (1, 0)


@pytest.mark.parametrize(
    "kwargs",
    [{"time_left": 1_000}, {"fetch": lambda file, path: False}],
    ids=["out of time", "replaced while downloading"],
)
def test_manifest_keeps_the_previous_version_when_nothing_is_stored(kwargs):
    previous = json.dumps({"a.parquet": "bronze/wind/old-key"}).encode()
    s3 = FakeS3({MANIFEST: previous, "bronze/wind/old-key": b"old"})

    result = run(s3, **kwargs)

    assert s3.objects[MANIFEST] == previous
    assert result["pending"] == 1


def test_empty_listing_fails_instead_of_wiping_the_manifest():
    with pytest.raises(RuntimeError):
        handler.ingest(FakeS3(), "bucket", "wind", lambda: 900_000, lambda _: [], write_file)


@pytest.mark.parametrize(
    ("dataset", "expected"),
    [("restricao_test", {"new": {}, "old": {"superseded": "true"}}), ("usina_conjunto", {})],
    ids=["monthly files expire", "plant snapshots are kept"],
)
def test_only_replaced_monthly_versions_are_marked_for_expiry(monkeypatch, dataset, expected):
    monkeypatch.setattr(handler, "bronze_key", lambda file: "new")
    monkeypatch.setattr(handler, "build_plan", lambda remote, stored: Plan([FILE], {FILE.name: "new"}))
    manifest = f"bronze/_manifest/{dataset}.json"
    s3 = FakeS3({manifest: json.dumps({FILE.name: "old"}).encode(), "old": b"old"})

    handler.ingest(s3, "bucket", dataset, lambda: 900_000, lambda _: [FILE], write_file)

    assert s3.tags == expected
