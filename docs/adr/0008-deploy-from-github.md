# 0008. Deploy code from GitHub, after an approval

- Status: accepted, not active until the steps below are done
- Date: 2026-12-24

## Context
CI tested every change, but a deployment meant running Terraform on a laptop. The version that runs on AWS could differ
from `main`, and nothing recorded who deployed what. The repository is public, so its logs are public too.

## Decision
After every check passes on `main`, GitHub plans the change with a role that only reads. If all of it is code, the
`deploy` job waits for an approval in the `production` environment. It then plans again, stops if the result
is not the approved one, and applies it.

GitHub signs in with short-lived OIDC tokens. No AWS key is stored.

| Change | Who applies it |
|---|---|
| Code of the ingestion, silver, dbt and the API | GitHub, after an approval |
| Permissions, budget, schedule, limits, alarms, planner and spend brake | A person, with Terraform |

Two layers enforce this. The role has no permission for most of the second row, and `scripts/check_plan.py` rejects a
plan that contains any of it.

## Alternatives considered
- **A role that can apply everything.** It would need to edit IAM roles, so it could give itself any permission.
- **Deploy without an approval.** Faster, but a mistake could reach AWS and cost money with nobody looking.
- **Store the plan as an artifact.** Artifacts of a public repository are public, and a plan contains an email address.
  The jobs share a fingerprint of the plan instead.

## Consequences
- The approval shows which resources and attributes change, not their values.
- A change that mixes code and permissions is applied by hand, in full.
- `glue:UpdateJob` and `codebuild:UpdateProject` cannot be limited to one attribute. IAM would accept a larger
  job from this role; only the plan check and the approval stop it.
- Anyone who can approve and push to `main` can run code with the permissions of the pipeline.

## Activation, once and in this order
1. In GitHub, create the environment `production` with a required reviewer, and allow only the branch `main`.
   Without the reviewer, GitHub would deploy with no approval.
2. Add the repository secrets `AWS_ACCOUNT_ID` and `ALERT_EMAIL`. They are not keys, but they stay out of the logs.
3. Apply Terraform by hand to create the roles.
4. Push to `main`.
