"""List the files ONS publishes, using the anonymous S3 listing."""

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass

BASE_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com"
DATASETS = (
    "restricao_coff_eolica_tm",
    "restricao_coff_eolica_detail_tm",
    "restricao_coff_fotovoltaica_tm",
    "restricao_coff_fotovoltaica_detail_tm",
    "usina_conjunto",
    "capacidade-geracao",
)
_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}


@dataclass(frozen=True)
class RemoteFile:
    dataset: str
    name: str
    url: str
    etag: str  # without the surrounding quotes
    size: int


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def list_files(dataset: str, fetch: Callable[[str], bytes] = _fetch) -> list[RemoteFile]:
    """Return the Parquet files of a dataset, following pagination."""
    files: list[RemoteFile] = []
    query = {"list-type": "2", "prefix": f"dataset/{dataset}/"}
    while True:
        root = ET.fromstring(fetch(f"{BASE_URL}/?{urllib.parse.urlencode(query)}"))
        for item in root.findall("s3:Contents", _NS):
            key = item.findtext("s3:Key", namespaces=_NS)
            if not key.endswith(".parquet"):
                continue
            files.append(
                RemoteFile(
                    dataset=dataset,
                    name=key.rsplit("/", 1)[-1],
                    url=f"{BASE_URL}/{urllib.parse.quote(key)}",
                    etag=item.findtext("s3:ETag", namespaces=_NS).strip('"'),
                    size=int(item.findtext("s3:Size", namespaces=_NS)),
                )
            )
        token = root.findtext("s3:NextContinuationToken", namespaces=_NS)
        if not token:
            return files
        query["continuation-token"] = token
