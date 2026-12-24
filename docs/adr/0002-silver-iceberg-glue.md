# 0002. Replace whole months in Iceberg with Glue

- Status: accepted
- Date: 2026-12-22

## Context
Silver holds 124 million rows, and any past month can be replaced. Readers must never see a month half loaded.

## Decision
A Glue 6.0 job in PySpark, with two G.1X workers and Flex execution, loads the files that changed and overwrites
their months in Iceberg tables. Rows are checked before any write. The state is saved after the commit.

## Alternatives considered
- **`MERGE` on the key.** It would keep rows that ONS removed from the file.
- **Plain Parquet folders.** An overwrite is not atomic: a query in the middle would read a mix.
- **Athena for this step too.** Cheaper to start, but quarantine and file checks are clearer and easier to test in Python.
- **EMR or Databricks.** More control, and more cost and setup than one short daily job needs.

## Consequences
- Repeating a load gives the same table. A crash only means loading the same months again.
- Flex is cheaper and can take longer to start, which is fine for a daily job.
- Every overwrite leaves old files behind, so the job expires snapshots older than seven days.
- Tables use Iceberg format 2, because Athena cannot read format 3.
