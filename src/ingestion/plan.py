"""Decide what to download. Pure functions: no network and no AWS calls.

Each ONS version gets its own key, so the stored keys are the record of what was already ingested.
"""

from dataclasses import dataclass

from ingestion.source import RemoteFile


@dataclass(frozen=True)
class Plan:
    downloads: list[RemoteFile]  # versions not stored yet
    current: dict[str, str]  # file name -> bronze key of the version ONS publishes now


def bronze_key(file: RemoteFile) -> str:
    """bronze/<dataset>/<name without .parquet>/etag=<etag>/<name>"""
    stem = file.name.removesuffix(".parquet")
    return f"bronze/{file.dataset}/{stem}/etag={file.etag}/{file.name}"


def build_plan(remote: list[RemoteFile], existing_keys: set[str]) -> Plan:
    """Compare what ONS publishes with the keys already stored in bronze."""
    current = {file.name: bronze_key(file) for file in remote}
    # "current" follows ONS even when it returns to a version that is already stored.
    downloads = [file for file in remote if current[file.name] not in existing_keys]
    return Plan(downloads=downloads, current=current)
