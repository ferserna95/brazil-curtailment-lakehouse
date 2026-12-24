import base64
import gzip
import json

import pytest

from api import handler

SUMMARY = {
    "generated_at": "2026-12-24T15:00:00+00:00",
    "data_through": "2026-12-23",
    "tables": {
        "months": [
            {"year": 2025, "month": 1, "source": "wind", "curtailed_gwh": 1.0},
            {"year": 2026, "month": 1, "source": "wind", "curtailed_gwh": 2.0},
            {"year": 2026, "month": 1, "source": "solar", "curtailed_gwh": 3.0},
        ]
    },
}


def get(path, **query):
    answer = handler.route(path, query, SUMMARY)
    return answer["statusCode"], json.loads(gzip.decompress(base64.b64decode(answer["body"])))


def test_summary_returns_everything():
    assert get("/v1/summary") == (200, SUMMARY)


def test_table_can_be_filtered():
    status, body = get("/v1/tables/months", year="2026", source="solar")
    assert status == 200
    assert body["rows"] == [SUMMARY["tables"]["months"][2]]
    assert body["data_through"] == "2026-12-23"


@pytest.mark.parametrize("path", ["/", "/v1/tables/secrets", "/v1/tables/../months", "/v2/summary"])
def test_unknown_paths_are_not_found(path):
    assert get(path)[0] == 404


@pytest.mark.parametrize("query", [{"year": "26"}, {"year": "abcd"}, {"source": "hydro"}, {"limit": "5"}])
def test_bad_filters_are_rejected(query):
    assert get("/v1/tables/months", **query)[0] == 400


def test_errors_are_not_cached_by_browsers():
    assert handler.route("/", {}, SUMMARY)["headers"]["cache-control"] == "no-store"


def test_the_file_is_read_again_only_after_five_minutes(monkeypatch):
    monkeypatch.setattr(handler, "_cache", {"loaded_at": None, "summary": None})
    reads = []

    def load():
        reads.append(1)
        return SUMMARY

    for now in (0, 299, 301):
        handler.lambda_handler({"rawPath": "/v1/summary"}, None, load=load, clock=lambda now=now: now)
    assert len(reads) == 2


def test_browsers_must_not_guess_the_content_type():
    for path in ("/v1/summary", "/"):
        assert handler.route(path, {}, SUMMARY)["headers"]["x-content-type-options"] == "nosniff"
