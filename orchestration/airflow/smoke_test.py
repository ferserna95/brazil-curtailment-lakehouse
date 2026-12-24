"""Run the DAG twice on real files. The first run must load them, and the second must find nothing to do.

docker compose run --rm airflow bash -c "airflow db migrate && python orchestration/airflow/smoke_test.py"
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "dags"))

from curtailment_local import PROJECT, STATE, curtailment_local  # noqa: E402

MONTHS = {"months": ["2024_04", "2024_10"]}


def states(day: int) -> dict[str, str]:
    run = curtailment_local().test(logical_date=datetime(2026, 12, day, tzinfo=UTC), run_conf=MONTHS)
    found = {f"{ti.task_id}[{ti.map_index}]": str(ti.state) for ti in run.get_task_instances()}
    print(f"run {day}: {run.state}", found, flush=True)
    return found


STATE.unlink(missing_ok=True)

first = states(10)
assert set(first.values()) == {"success"}, "every task of the first run must succeed"
assert sum(name.startswith("download_file") for name in first) == 4, "two months of wind and solar"
assert (PROJECT / "site" / "data" / "summary.json").stat().st_size > 0

second = states(11)
assert second.pop("find_changes[-1]") == "success"
assert set(second.values()) == {"skipped"}, "the second run must do nothing"
print("smoke test passed")
