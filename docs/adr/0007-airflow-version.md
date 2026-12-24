# 0007. Keep an Airflow version for local use

- Status: accepted
- Date: 2026-12-24

## Context
[ADR 0004](0004-step-functions.md) chose Step Functions because a server that is always on does not fit the budget.
Many teams already run Airflow, so it is useful to know how this pipeline would look there.

## Decision
Write the same daily run as an Airflow DAG that works locally, with DuckDB and real files. CI runs it twice from start
to end: the first run must load data, and the second must skip it. It shares the change detection, the download
and the dbt models with production.

## Alternatives considered
- **Make Airflow start the AWS steps.** Two orchestrators could load the same data, and each test would cost money.
- **Only describe it.** A DAG that nobody runs stops working without anyone noticing.

## Consequences
- Anyone with Docker can see the pipeline work without an AWS account.
- The DAG proves the orchestration, not the Glue job. The Spark tests cover that.
- There are two definitions of the same flow. A change in the order of the steps has to be made in both.
- dbt has its own Python environment inside the image, because its dependencies clash with Airflow's.
