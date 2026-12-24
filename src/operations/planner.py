"""Decide what the daily run has to do, and whether it can afford it.

AWS publishes costs hours late, so a budget alone cannot stop a load in time. This check adds up the seconds
that Glue itself reports, which are current, before every load.
"""

import hashlib
import json
import os
from datetime import UTC, datetime

MANIFESTS = "bronze/_manifest/restricao_"  # the monthly datasets, the ones that silver loads
GOLD_STATE = "ops/gold.json"


def read_json(s3, bucket: str, key: str) -> dict:
    try:
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    except s3.exceptions.NoSuchKey:
        return {}


def glue_cost(runs: list[dict], now: datetime, usd_per_dpu_hour: float) -> float:
    """List-price cost of the runs started this month."""
    seconds = 0.0
    for run in runs:
        started = run["StartedOn"].astimezone(UTC)
        if (started.year, started.month) == (now.year, now.month):
            seconds += run.get("DPUSeconds") or run.get("ExecutionTime", 0) * run.get("MaxCapacity", 2)
    return seconds / 3600 * usd_per_dpu_hour


def plan(s3, glue, bucket: str, job: str, now: datetime, price: float, limit: float, max_run: float) -> dict:
    listing = s3.list_objects_v2(Bucket=bucket, Prefix=MANIFESTS).get("Contents", [])
    if not listing:
        raise RuntimeError("No bronze manifests: run the ingestion first")

    pending, digest = {}, hashlib.md5(usedforsecurity=False)
    for entry in sorted(listing, key=lambda e: e["Key"]):
        dataset = entry["Key"].rsplit("/", 1)[-1].removesuffix(".json")
        manifest = read_json(s3, bucket, entry["Key"])
        loaded = read_json(s3, bucket, f"silver/_state/{dataset}.json")
        changed = sum(loaded.get(name) != key for name, key in manifest.items())
        if changed:
            pending[dataset] = changed
        digest.update(json.dumps(manifest, sort_keys=True).encode())

    runs = [r for page in glue.get_paginator("get_job_runs").paginate(JobName=job) for r in page["JobRuns"]]
    spent = glue_cost(runs, now, price)
    changed_at = max(entry["LastModified"] for entry in listing)
    return {
        "pending_files": sum(pending.values()),
        "datasets": ",".join(pending),
        "fingerprint": digest.hexdigest(),
        "gold_outdated": read_json(s3, bucket, GOLD_STATE).get("fingerprint") != digest.hexdigest(),
        "glue_cost_usd": round(spent, 4),
        "within_limit": spent + max_run <= limit,
        "days_since_change": (now - changed_at).days,
    }


def lambda_handler(event, context):
    import boto3  # provided by the Lambda runtime

    result = plan(
        boto3.client("s3"),
        boto3.client("glue"),
        os.environ["LAKE_BUCKET"],
        os.environ["GLUE_JOB"],
        datetime.now(UTC),
        float(os.environ["USD_PER_DPU_HOUR"]),
        float(os.environ["GLUE_MONTHLY_LIMIT_USD"]),
        float(os.environ["MAX_RUN_USD"]),
    )
    print(json.dumps(result))
    return result
