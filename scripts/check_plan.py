"""Decide whether GitHub may apply a Terraform plan, and describe it without showing any value.

    terraform show -json plan.tfplan | python scripts/check_plan.py

The repository is public, and so are its logs: a plan contains an email address and account details.
"""

import hashlib
import json
import os
import sys

# Address without its index -> attributes that may change. None means any, also creating and deleting.
ALLOWED = {
    "aws_codebuild_project.dbt": {"source"},
    "aws_glue_job.silver": {"command", "default_arguments"},
    "aws_lambda_function.api": {"source_code_hash"},
    "aws_lambda_function.ingestion": {"source_code_hash"},
    "aws_s3_object.dbt": None,
    "aws_s3_object.silver_package": None,
    "aws_s3_object.silver_script": None,
}


def review(plan: dict) -> dict:
    lines, blocked, content = [], [], []
    for item in plan.get("resource_changes", []):
        change, address = item["change"], item["address"]
        if change["actions"] in (["no-op"], ["read"]):
            continue
        before, after = change.get("before") or {}, change.get("after") or {}
        unknown = change.get("after_unknown") or {}
        # tags_all and values that AWS computes are not a decision of this change.
        fields = {k for k in {*before, *after} if before.get(k) != after.get(k) and not unknown.get(k)}
        allowed = ALLOWED.get(address.split("[")[0], set())
        lines.append(f"{'/'.join(change['actions'])} {address}: {', '.join(sorted(fields))}")
        if allowed is not None and (change["actions"] != ["update"] or not fields <= allowed):
            blocked.append(address)
        content.append([address, change["actions"], after])
    fingerprint = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return {"lines": sorted(lines), "blocked": sorted(blocked), "fingerprint": fingerprint}


def main() -> None:
    result = review(json.load(sys.stdin))
    print("\n".join(result["lines"]) or "Nothing to change.")
    if result["blocked"]:
        print(f"::warning::Not deployed. Apply by hand, after a review: {', '.join(result['blocked'])}")

    expected = os.environ.get("EXPECTED_FINGERPRINT")
    if expected and expected != result["fingerprint"]:
        sys.exit("The plan is not the one that was approved. Run the workflow again.")

    if path := os.environ.get("GITHUB_OUTPUT"):
        ready = bool(result["lines"]) and not result["blocked"]
        with open(path, "a", encoding="utf-8") as out:
            out.write(f"ready={str(ready).lower()}\nfingerprint={result['fingerprint']}\n")


if __name__ == "__main__":
    main()
