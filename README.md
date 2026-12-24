# brazil-curtailment-lakehouse

An AWS lakehouse on wind and solar curtailment in Brazil: how much energy is cut, where, why,
and how the figures change when the grid operator revises them.

**Status:** phases 0 (foundations), 1 (bronze), 2 (silver) and 3 (gold) done. A dbt star schema runs on Athena, and on DuckDB for tests without AWS.

## Data
[ONS open data](https://dados.ons.org.br), Creative Commons Attribution.

## Local checks
Requires Terraform 1.11 or newer. No AWS credentials are needed.

```powershell
./scripts/check.ps1
```
