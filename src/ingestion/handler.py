"""Lambda entry point: copy new ONS file versions to the bronze layer.

For each dataset the manifest (bronze/_manifest/<dataset>.json) says which stored version is
current. It is written after the uploads, so it never points to a missing object.
"""

import json
import logging
import os
import shutil
import tempfile
import urllib.error
import urllib.request

from ingestion.plan import bronze_key, build_plan
from ingestion.source import DATASETS, RemoteFile, list_files

log = logging.getLogger()
log.setLevel(logging.INFO)

SAFETY_MARGIN_MS = 90_000
# Old versions of the monthly files expire (see infra/bronze.tf). The small plant snapshots are kept:
# they are the only history of plant changes.
EXPIRING_PREFIX = "restricao_"


def download(file: RemoteFile, path: str) -> bool:
    """Download exactly the listed version. False if ONS replaced it in the meantime."""
    request = urllib.request.Request(file.url, headers={"If-Match": f'"{file.etag}"'})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, open(path, "wb") as out:
            shutil.copyfileobj(response, out)
    except urllib.error.HTTPError as error:
        if error.code == 412:
            return False
        raise
    return True


def existing_keys(s3, bucket: str, prefix: str) -> set[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    return {item["Key"] for page in pages for item in page.get("Contents", [])}


def read_manifest(s3, bucket: str, key: str, stored: set[str]) -> dict[str, str]:
    if key not in stored:
        return {}
    return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())


def tag_superseded(s3, bucket: str, previous: dict[str, str], current: dict[str, str]) -> None:
    """Mark versions that stopped being current, and unmark those that are current again."""
    for name, key in current.items():
        old = previous.get(name)
        if old == key:
            continue
        s3.put_object_tagging(Bucket=bucket, Key=key, Tagging={"TagSet": []})
        if old:
            tags = {"TagSet": [{"Key": "superseded", "Value": "true"}]}
            s3.put_object_tagging(Bucket=bucket, Key=old, Tagging=tags)


def ingest(s3, bucket: str, dataset: str, time_left_ms, lister=list_files, fetch=download) -> dict:
    remote = lister(dataset)
    if not remote:
        raise RuntimeError(f"ONS lists no files for {dataset}")

    manifest_key = f"bronze/_manifest/{dataset}.json"
    stored = existing_keys(s3, bucket, f"bronze/{dataset}/")
    stored |= existing_keys(s3, bucket, manifest_key)
    previous = read_manifest(s3, bucket, manifest_key, stored)
    plan = build_plan(remote, stored)

    downloaded = 0
    for file in plan.downloads:
        if time_left_ms() < SAFETY_MARGIN_MS:
            break  # the next run picks up what is left
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, file.name)
            if not fetch(file, path):
                continue
            key = bronze_key(file)
            s3.upload_file(path, bucket, key)
        stored.add(key)
        downloaded += 1

    current = {}
    for name, key in plan.current.items():
        if key in stored:
            current[name] = key
        elif name in previous:
            current[name] = previous[name]

    if current != previous:
        if dataset.startswith(EXPIRING_PREFIX):
            tag_superseded(s3, bucket, previous, current)
        s3.put_object(
            Bucket=bucket,
            Key=manifest_key,
            Body=json.dumps(current, indent=2, sort_keys=True).encode(),
        )

    result = {
        "dataset": dataset,
        "listed": len(remote),
        "downloaded": downloaded,
        "pending": len(plan.downloads) - downloaded,
    }
    log.info(json.dumps(result))
    return result


def lambda_handler(event, context):
    import boto3  # provided by the Lambda runtime

    s3 = boto3.client("s3")
    bucket = os.environ["BRONZE_BUCKET"]
    datasets = event.get("datasets", DATASETS)
    return [ingest(s3, bucket, name, context.get_remaining_time_in_millis) for name in datasets]
