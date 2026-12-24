import importlib.util
import io
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "check_plan", Path(__file__).parents[2] / "scripts" / "check_plan.py"
)
check_plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_plan)


def plan(address, before, after, actions=("update",), unknown=None):
    change = {"actions": list(actions), "before": before, "after": after, "after_unknown": unknown or {}}
    return {"resource_changes": [{"address": address, "change": change}]}


def test_new_code_may_be_deployed():
    new_code = plan(
        "aws_lambda_function.api",
        {"source_code_hash": "a", "last_modified": "yesterday", "memory_size": 256},
        {"source_code_hash": "b", "memory_size": 256},
        unknown={"last_modified": True},
    )
    result = check_plan.review(new_code)
    assert result["blocked"] == []
    assert result["lines"] == ["update aws_lambda_function.api: source_code_hash"]


def test_a_package_may_be_replaced():
    new_package = plan("aws_s3_object.dbt", {"key": "a"}, {"key": "b"}, actions=("create", "delete"))
    assert check_plan.review(new_package)["blocked"] == []


@pytest.mark.parametrize(
    "change",
    [
        plan("aws_glue_job.silver", {"number_of_workers": 2}, {"number_of_workers": 50}),
        plan("aws_lambda_function.api", {"memory_size": 256}, {"memory_size": 10240}),
        plan("aws_lambda_function.api", {"source_code_hash": "a"}, None, actions=("delete",)),
        plan('aws_lambda_function.operations["brake"]', {"source_code_hash": "a"}, {"source_code_hash": "b"}),
        plan("aws_scheduler_schedule.daily", {"state": "DISABLED"}, {"state": "ENABLED"}),
        plan("aws_budgets_budget.monthly", {"limit_amount": "4"}, {"limit_amount": "400"}),
        plan('aws_iam_role_policy.github_read["plan"]', {"policy": "a"}, {"policy": "b"}),
        plan("aws_instance.new", None, {"instance_type": "p5.48xlarge"}, actions=("create",)),
    ],
)
def test_cost_permissions_and_the_brake_are_applied_by_hand(change):
    assert check_plan.review(change)["blocked"] == [change["resource_changes"][0]["address"]]


def test_the_output_shows_no_values(capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    change = plan("aws_budgets_budget.monthly", {"email": "old@example.com"}, {"email": "new@example.com"})
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(change)))
    check_plan.main()
    assert "example.com" not in capsys.readouterr().out


def test_a_different_plan_than_the_approved_one_stops(monkeypatch):
    change = plan("aws_s3_object.dbt", {"key": "a"}, {"key": "b"})
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(change)))
    monkeypatch.setenv("EXPECTED_FINGERPRINT", "another")
    with pytest.raises(SystemExit, match="not the one that was approved"):
        check_plan.main()
