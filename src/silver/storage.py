"""Small JSON documents next to the data: S3 in AWS, a folder in local runs."""

import json
from pathlib import Path


class JsonStore:
    def __init__(self, root: str):
        self.root = root.rstrip("/")
        self.s3 = None
        if self.root.startswith("s3://"):
            import boto3

            self.s3 = boto3.client("s3")
            self.bucket = self.root.removeprefix("s3://")

    def read(self, key: str) -> dict:
        """Return {} when the document does not exist."""
        if self.s3 is None:
            path = Path(self.root, key)
            return json.loads(path.read_text()) if path.exists() else {}
        try:
            return json.loads(self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())
        except self.s3.exceptions.NoSuchKey:
            return {}

    def write(self, key: str, document: dict) -> None:
        body = json.dumps(document, indent=2, sort_keys=True)
        if self.s3 is None:
            path = Path(self.root, key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        else:
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=body.encode())
