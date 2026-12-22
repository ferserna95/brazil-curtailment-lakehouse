# brazil-curtailment-lakehouse

An AWS lakehouse on wind and solar curtailment in Brazil: how much energy is cut, where, why,
and how the figures change when the grid operator revises them.

**Status:** phases 0 (foundations) and 1 (bronze ingestion) done. The full ONS history is in S3; a second run downloads nothing.

## Data
[ONS open data](https://dados.ons.org.br), Creative Commons Attribution.

## Local checks
Requires Terraform 1.11 or newer. No AWS credentials are needed.

```powershell
./scripts/check.ps1
```
