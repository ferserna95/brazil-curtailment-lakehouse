# 0006. Serve one prepared file through a read-only API

- Status: accepted
- Date: 2026-12-23

## Context
The dashboard is public and needs data that changes at most once a day. Whatever it calls can be called by anyone.

## Decision
After each dbt build, `dbt/export.py` writes the few aggregates that the dashboard uses to one JSON file. A Lambda
behind an API Gateway HTTP API serves it, compressed, from memory. Its role can read only that file.

## Alternatives considered
- **Query Athena on each request.** More flexible, but every visitor would start queries that cost money.
- **Make the file public in S3.** Simpler, but it opens the bucket and has no limit on requests.
- **Publish the file with the static site.** Cheapest, but each update would need a commit from AWS to the repository.

## Consequences
- The cost of a request is small and known. A visit sends about 39 KB.
- If the API is closed, the dashboard shows a copy of the data published with the page, and says so.
- New questions need a new aggregate in the export, not only a change in the dashboard.
- The export stops if a table is empty or if the totals disagree, so a bad build does not replace good data.
