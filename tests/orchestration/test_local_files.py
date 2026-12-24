import importlib.util
import json
from pathlib import Path

import pytest

from ingestion.source import RemoteFile

PATH = Path(__file__).parents[2] / "orchestration" / "airflow" / "include" / "local_files.py"
spec = importlib.util.spec_from_file_location("local_files", PATH)
local_files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local_files)


def lister(etag):
    return lambda dataset: [
        RemoteFile(dataset, f"{dataset.upper()}_{month}.parquet", "https://example.com", etag, 1)
        for month in ("2026_10", "2026_11")
    ]


def test_after_recording_only_new_versions_are_changes(tmp_path):
    state = tmp_path / "state.json"
    first = local_files.changed_files(["2026_11"], local_files.read_state(state), lister("a"))
    assert [f["name"][-15:-8] for f in first] == ["2026_11", "2026_11"]  # wind and solar

    local_files.record(first, state)
    assert local_files.changed_files(["2026_11"], local_files.read_state(state), lister("a")) == []
    assert len(local_files.changed_files(["2026_11"], local_files.read_state(state), lister("b"))) == 2
    assert len(json.loads(state.read_text())) == 2


def test_a_month_that_ons_does_not_have_is_an_error():
    with pytest.raises(ValueError, match="2030_01"):
        local_files.changed_files(["2030_01"], {}, lister("a"))


def test_a_file_that_changed_meanwhile_does_not_replace_the_good_copy(tmp_path):
    file = local_files.changed_files(["2026_11"], {}, lister("a"))[0]
    good = tmp_path / file["dataset"] / file["name"]
    good.parent.mkdir()
    good.write_text("good")
    with pytest.raises(RuntimeError):
        local_files.fetch(file, tmp_path, lambda remote, path: False)
    assert good.read_text() == "good"
