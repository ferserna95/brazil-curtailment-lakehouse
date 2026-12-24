"""Read-only public API over one small JSON file. It never queries Athena, so a visit cannot start a scan."""

import base64
import gzip
import json
import os
import time

SECONDS_IN_MEMORY = 300
SOURCES = ("wind", "solar")

_cache = {"loaded_at": None, "summary": None}


def load_from_s3() -> dict:
    import boto3  # provided by the Lambda runtime

    body = boto3.client("s3").get_object(Bucket=os.environ["LAKE_BUCKET"], Key="api/summary.json")["Body"]
    return json.loads(body.read())


def reply(status: int, body: dict) -> dict:
    """Always compressed: ten times less traffic, which AWS charges for. With curl, add --compressed."""
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return {
        "statusCode": status,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "content-encoding": "gzip",
            "cache-control": "public, max-age=3600" if status == 200 else "no-store",
            "x-content-type-options": "nosniff",
        },
        "isBase64Encoded": True,
        "body": base64.b64encode(gzip.compress(text.encode(), compresslevel=6)).decode(),
    }


def route(path: str, query: dict, summary: dict) -> dict:
    tables = summary["tables"]
    about = {k: v for k, v in summary.items() if k != "tables"}
    if path == "/v1/summary":
        return reply(200, summary)
    if path == "/v1/tables":
        return reply(200, about | {"tables": sorted(tables), "filters": ["year", "source"]})

    name = path.removeprefix("/v1/tables/")
    if name == path or name not in tables:
        return reply(404, {"error": "not found", "tables": sorted(tables)})

    unknown = sorted(set(query) - {"year", "source"})
    if unknown:
        return reply(400, {"error": f"unknown filters: {', '.join(unknown)}"})
    year, source = query.get("year"), query.get("source")
    if year is not None and not (year.isascii() and year.isdigit() and len(year) == 4):
        return reply(400, {"error": "year must have four digits"})
    if source is not None and source not in SOURCES:
        return reply(400, {"error": "source must be wind or solar"})
    rows = [
        row
        for row in tables[name]
        if (year is None or row["year"] == int(year)) and (source is None or row["source"] == source)
    ]
    return reply(200, about | {"table": name, "rows": rows})


def lambda_handler(event, context, load=load_from_s3, clock=time.monotonic):
    now = clock()
    if _cache["loaded_at"] is None or now - _cache["loaded_at"] > SECONDS_IN_MEMORY:
        _cache.update(summary=load(), loaded_at=now)
    return route(event["rawPath"], event.get("queryStringParameters") or {}, _cache["summary"])
