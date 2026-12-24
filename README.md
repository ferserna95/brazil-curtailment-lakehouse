# brazil-curtailment-lakehouse

An AWS lakehouse on wind and solar curtailment in Brazil: how much energy is cut, where, why,
and how the figures change when the grid operator revises them.

**Status:** phases 0 to 4 done. A daily Step Functions run loads what ONS changed, rebuilds the dbt star schema and stops before it can pass a spend limit.

## Data
[ONS open data](https://dados.ons.org.br), Creative Commons Attribution.

## Local checks
Requires Terraform 1.11 or newer. No AWS credentials are needed.

```powershell
./scripts/check.ps1
```
