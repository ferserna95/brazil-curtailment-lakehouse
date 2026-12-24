import io
import json
from datetime import UTC, datetime, timedelta

import pytest

from operations.planner import plan

NOW = datetime(2026, 12, 28, 15, tzinfo=UTC)
WIND, SOLAR = "restricao_coff_eolica_tm", "restricao_coff_fotovoltaica_tm"


class FakeS3:
    class exceptions:
        class NoSuchKey(Exception):
            pass

    def __init__(self, documents, modified):
        self.documents, self.modified = documents, modified

    def list_objects_v2(self, Bucket, Prefix):
        keys = [k for k in self.documents if k.startswith(Prefix)]
        return {"Contents": [{"Key": k, "LastModified": self.modified} for k in keys]} if keys else {}

    def get_object(self, Bucket, Key):
        if Key not in self.documents:
            raise self.exceptions.NoSuchKey
        return {"Body": io.BytesIO(json.dumps(self.documents[Key]).encode())}


class FakeGlue:
    def __init__(self, runs):
        self.runs = runs

    def get_paginator(self, name):
        assert name == "get_job_runs"
        return self

    def paginate(self, JobName):
        return [{"JobRuns": self.runs}]


def decide(documents, runs=(), modified=NOW):
    return plan(FakeS3(documents, modified), FakeGlue(list(runs)), "lake", "job", NOW, 0.2, 2.0, 0.4)


def lake(wind="v1", wind_loaded="v1", **extra):
    return {
        f"bronze/_manifest/{WIND}.json": {"w": wind},
        f"bronze/_manifest/{SOLAR}.json": {"s": "v1"},
        "bronze/_manifest/usina_conjunto.json": {"u": "v9"},  # not loaded by silver
        f"silver/_state/{WIND}.json": {"w": wind_loaded},
        f"silver/_state/{SOLAR}.json": {"s": "v1"},
        **extra,
    }


def test_only_datasets_with_changes_are_loaded():
    result = decide(lake(wind="v2"))
    assert (result["pending_files"], result["datasets"]) == (1, WIND)


def test_gold_is_rebuilt_until_it_matches_bronze():
    first = decide(lake())
    assert first["pending_files"] == 0
    assert first["gold_outdated"]  # for example, dbt failed yesterday after silver was loaded

    done = lake(**{"ops/gold.json": {"fingerprint": first["fingerprint"]}})
    assert not decide(done)["gold_outdated"]


def test_only_this_month_counts_and_the_next_run_must_fit():
    november = {"StartedOn": datetime(2026, 11, 30, 12, tzinfo=UTC), "DPUSeconds": 360_000.0}
    run = {"StartedOn": datetime(2026, 12, 5, tzinfo=UTC), "DPUSeconds": 28_800.0}  # 8 DPU-hours
    running = {"StartedOn": datetime(2026, 12, 6, tzinfo=UTC), "ExecutionTime": 1800, "MaxCapacity": 2.0}

    within = decide(lake(), [november, run])
    assert within["glue_cost_usd"] == pytest.approx(1.6)
    assert within["within_limit"]  # 1.60 + 0.40 is exactly the limit
    assert not decide(lake(), [run, running])["within_limit"]


def test_age_of_the_last_change():
    assert decide(lake(), modified=NOW - timedelta(days=5, hours=3))["days_since_change"] == 5


def test_an_empty_lake_is_an_error():
    with pytest.raises(RuntimeError, match="manifests"):
        decide({})
