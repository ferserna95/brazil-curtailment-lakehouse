# 0004. Orchestrate with Step Functions instead of Airflow

- Status: accepted
- Date: 2026-12-23

## Context
One run a day, with five steps, one branch and a few waits. The budget for everything is USD 4 a month.

## Decision
EventBridge Scheduler starts a Step Functions state machine. It ingests, asks a planner Lambda what is outdated
and whether the load is affordable, and runs only the steps that are needed.

## Alternatives considered
- **Managed Airflow (MWAA).** Its environment is billed around the clock and costs far more than the budget.
- **Airflow on a small server.** Possible, but the server needs patches, backups and monitoring of its own.
- **Glue workflows.** Fine for Glue jobs, limited for everything else.

## Consequences
- There is nothing to pay for or maintain between runs.
- Retries, waits and errors are part of the definition, and each run can be inspected in the console.
- With dozens of pipelines, dependencies between them, or frequent backfills, Airflow would be the better choice.
