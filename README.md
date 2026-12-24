# Brazil wind and solar curtailment: an AWS lakehouse

Brazil's grid operator (ONS) cut **32.4 TWh** of wind and solar energy in 2026 up to 22 December:
**18.8%** of what those plants could have produced. This project turns ONS's open data into a tested,
versioned model that answers how much is cut, where, when and why, and **how the figures change when ONS
rewrites them**. It runs every day on AWS inside a budget of USD 4 a month.

**[Open the dashboard](https://ferserna95.github.io/brazil-curtailment-lakehouse/)**

![Dashboard: key figures for 2026 and a map with one circle per plant](docs/images/dashboard.png)

## What the data shows

| | Energy cut | Share of the available energy |
|---|---|---|
| 2023 (wind only) | 2.8 TWh | 3.0% |
| 2024 (solar from April) | 10.1 TWh | 7.5% |
| 2025 | 28.5 TWh | 16.7% |
| 2026, to 22 December | 32.4 TWh | 18.8% |

- **Energy surplus** explains 72.4% of the energy cut in 2026. Grid limits explain the rest.
- **Rio Grande do Norte** loses the most: 11.0 TWh, or 26.9% of its available energy.
- **History moves.** On 23 December 2026 ONS replaced every file since 2021, and the total for 2025 fell
  from 37.2 to 28.5 TWh. The pipeline kept both versions, so the change can be measured by plant and month.

Available energy is actual generation plus the energy cut. Definitions and source problems are in
[docs/data-source.md](docs/data-source.md).

## Architecture

```mermaid
flowchart TB
    ONS[("ONS open data<br/>S3, Parquet")] --> L

    subgraph daily["Step Functions, every day at 15:00 São Paulo"]
        L["Lambda<br/>copies the files that changed"] --> P["Lambda<br/>anything new? can we afford it?"]
        P --> G["Glue, PySpark<br/>cleans and checks"]
        G --> D["dbt on Athena<br/>models and tests"]
    end

    L --> B[("Bronze<br/>every file version")]
    B --> G
    G --> SI[("Silver<br/>Iceberg")]
    SI --> D
    D --> GO[("Gold<br/>star schema")]
    D --> J[("Summary<br/>one JSON file")]
    J --> A["Lambda + API Gateway<br/>read-only API"]
    A --> W["Dashboard<br/>static site"]

    M["Budget at 80%<br/>or unusual traffic"] --> K["Lambda<br/>spend brake"]
    K -. "pauses (budget only)" .-> L
    K -. closes .-> A

    classDef store fill:#e4eff7,stroke:#0072b2,color:#14242f
    classDef step fill:#ffffff,stroke:#51626e,color:#14242f
    classDef guard fill:#fdf0e6,stroke:#c44f00,color:#14242f
    class ONS,B,SI,GO,J store
    class L,P,G,D,A,W step
    class M,K guard
    style daily fill:#f6f9fa,stroke:#9fb0ba,color:#14242f
```

| Layer | What it holds | Size |
|---|---|---|
| Bronze | Every version of every ONS file, stored under its ETag | 192 monthly files, plus plant snapshots |
| Silver | Typed Iceberg tables, a quarantine table and a load audit | 123.7 million rows |
| Gold | Star schema: 3 fact and 5 dimension tables, plant history as SCD type 2 | 17.1 million half-hour facts |

## Engineering choices

| Decision | Why |
|---|---|
| [Store each source file under its ETag](docs/adr/0001-bronze-versions.md) | ONS rewrites history in place. Runs are idempotent and old versions can be compared |
| [Replace whole months in Iceberg with Glue](docs/adr/0002-silver-iceberg-glue.md) | A `MERGE` would keep rows that ONS removed |
| [dbt on Athena, tested on DuckDB](docs/adr/0003-gold-dbt-athena.md) | The same models run on a laptop, in CI and on AWS |
| [Step Functions, not Airflow](docs/adr/0004-step-functions.md) | One daily run does not justify a server that is always on |
| [An Airflow version for local use](docs/adr/0007-airflow-version.md) | The same flow as a DAG, run from start to end in CI |
| [Three spend controls](docs/adr/0005-spend-controls.md) | AWS reports costs hours late, so a budget alert is not enough |
| [An API over one prepared file](docs/adr/0006-public-api.md) | The public can never start a query that costs money |
| [Deploy code from GitHub, after an approval](docs/adr/0008-deploy-from-github.md) | GitHub can replace code, but not permissions, limits or the spend brake |

**Quality.** Files with missing columns, or with more than 1% of invalid rows, stop the load before any write.
Repeated keys that disagree go to quarantine. dbt checks keys, relationships, grain, and that gold adds up to silver.

**Tests.** CI runs Python unit tests, Spark tests on the Spark and Iceberg versions of Glue 6.0, the dbt build
on real ONS files, the Airflow version from start to end, and Terraform tests of the security and cost rules. No AWS credentials are needed.

**Security.** Each service has its own role, limited to the actions and paths it uses. The bucket is private.
No access keys are stored in the repository.

**Monitoring.** Emails for a failed run, for two days without a successful one, for a source that stops
publishing, and for spend.

## Cost

About **USD 1 to 2 a month** (estimate from list prices). In December 2026, Glue used about USD 0.25 in total,
including the load of the full history, reloads and tests. The daily run ends in seconds when ONS has changed nothing.

The brake has been tested on AWS: 300 requests in a minute made the API close itself about two and a half
minutes after they started, without touching the daily run.

## Run it locally

No AWS account needed. Requires Python 3.13. This downloads two months of real data and takes a few minutes.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
pip install -r requirements-dev.txt "dbt-core==1.12.8" "dbt-duckdb==1.12.0"

$env:PYTHONPATH = "src"
$env:PYTHONUTF8 = "1"
$env:DUCKDB_PATH = "$PWD/local.duckdb"
python scripts/local_silver.py --download 2024_04,2024_10 --current ons --previous ons --out $env:DUCKDB_PATH
dbt build --project-dir dbt --profiles-dir dbt
python dbt/export.py --duckdb $env:DUCKDB_PATH --out site/data/summary.json
python scripts/serve.py   # http://localhost:8765
```

Tests: `pytest`, and `./scripts/check.ps1` for Terraform 1.11 or newer.

To run the same steps [on Airflow](orchestration/airflow/README.md), with Docker: `docker compose up --build` in
`orchestration/airflow`.

## Deploy to AWS

This creates resources that cost money. The daily run starts turned off.

```powershell
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply    # bucket for the Terraform state

# Copy infra/backend.hcl.example and infra/terraform.tfvars.example without ".example" and fill them in.
terraform -chdir=infra init "-backend-config=backend.hcl"
terraform -chdir=infra apply
```

Confirm the subscription email, run the `br-curtailment-daily` state machine once, and then set
`schedule_enabled = true`. To delete everything, run `./scripts/destroy.ps1`.

## Limits

- ONS no longer publishes the files of 22 December 2026. A new deployment has nothing to compare with,
  so its revision table marks every plant as added. The local run uses the same files twice and shows no revisions.
- The model covers wind and solar groups of plants. Silver also has data by generating unit, which gold does not use yet.
- The map places 292 of 295 plants, and draws transmission lines straight between substations.

## Repository

| Folder | Content |
|---|---|
| `src/` | Ingestion, Glue job, planner, spend brake and API |
| `dbt/` | Gold models, tests and the export for the API |
| `orchestration/airflow/` | The daily run as an Airflow DAG, for local use |
| `infra/` | Terraform, with its tests |
| `site/` | Dashboard, without a framework or build step, published by GitHub Pages |
| `tests/`, `scripts/` | Python tests, and tools for local use |
| `docs/` | Decisions and notes on the source |

## Data and license

Data: [ONS open data](https://dados.ons.org.br), Creative Commons Attribution. This is not an official ONS product.
Code: see [LICENSE](LICENSE).

Built by Fernando Serna, electrical and data engineer.
