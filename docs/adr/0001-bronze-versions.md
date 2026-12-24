# 0001. Store each version of a source file under its ETag

- Status: accepted
- Date: 2026-12-22

## Context
ONS publishes one Parquet file per month and rewrites it in place, sometimes months later. It keeps no history.
On 2026-12-23 it replaced all 192 files at once, with new values and new columns.

## Decision
List the ONS bucket, compare the ETag of each file with the ones already stored, and download only new versions to
`bronze/<dataset>/<file>/etag=<etag>/`. A manifest per dataset says which version is current. It is written last.

## Alternatives considered
- **Download everything every day.** Simple, but it moves about 1 GB to find out that little changed.
- **Watermark by date.** It would miss changes to old months, which are the interesting ones.
- **S3 versioning.** It keeps versions, but not which ones were current together, and it is harder to query.

## Consequences
- Running twice downloads nothing the second time. A run that stops halfway continues where it stopped.
- The download asks for the exact ETag, so a file that changes meanwhile is not stored under the wrong version.
- Replaced monthly files expire, to limit storage. A version worth keeping has to be copied elsewhere, as was
  done with the one of 22 December.
