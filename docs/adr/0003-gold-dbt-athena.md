# 0003. Build gold with dbt on Athena, and test it on DuckDB

- Status: accepted
- Date: 2026-12-23

## Context
Gold needs a star schema with documented tests. Developing against AWS is slow and costs money on every attempt.

## Decision
dbt models with two targets: Athena in production, run by CodeBuild, and DuckDB on a laptop and in CI. The few
differences between them live in `dbt/macros/portable.sql`. Every run rebuilds all of gold.

## Alternatives considered
- **Incremental models.** ONS can rewrite any month, so each run would have to find what changed. A full run reads
  about 0.3 GB, which costs a fraction of a cent.
- **Redshift Serverless.** Faster for many users, but its smallest use costs more than this whole project.
- **Models in Spark.** They would work, but analysts can read and change SQL more easily.

## Consequences
- CI proves the models on real ONS files without AWS credentials.
- The SQL must stay within what both engines support.
- The choice should be reviewed if gold grows enough for a full rebuild to matter.
