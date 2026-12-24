"""What the local pipeline has already loaded, and what ONS changed since. Standard library only."""

import json
import os
from dataclasses import asdict
from pathlib import Path

from ingestion.handler import download
from ingestion.plan import bronze_key, build_plan
from ingestion.source import RemoteFile, list_files

DATASETS = ("restricao_coff_eolica_tm", "restricao_coff_fotovoltaica_tm")


def read_state(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def changed_files(months: list[str], state: dict[str, str], lister=list_files) -> list[dict]:
    """The files of these months whose current version is not loaded. Same rule as the ingestion Lambda."""
    files = [f for name in DATASETS for f in lister(name) if f.name[-15:-8] in months]
    missing = set(months) - {f.name[-15:-8] for f in files}
    if missing:
        raise ValueError(f"ONS has no files for {sorted(missing)}")
    return [asdict(f) for f in build_plan(files, set(state.values())).downloads]


def fetch(file: dict, folder: Path, downloader=download) -> str:
    """Replace the local copy only when the new one is complete."""
    remote = RemoteFile(**file)
    target = folder / remote.dataset / remote.name
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    if not downloader(remote, str(partial)):
        raise RuntimeError(f"{remote.name} changed after it was listed: run again")
    os.replace(partial, target)
    return remote.name


def record(files: list[dict], path: Path) -> None:
    """Called last: if a step fails before, the next run repeats the work."""
    state = read_state(path) | {f["name"]: bronze_key(RemoteFile(**f)) for f in files}
    path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
