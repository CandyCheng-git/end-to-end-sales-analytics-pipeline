# End-to-End Sales Analytics Pipeline

A local ELT project built with Python, DuckDB, dbt and Docker Compose. It started with a small sample of sales transactions and now uses the [Olist Brazilian e-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

The goal is to build a sales reporting pipeline that can answer questions about order value, product and seller performance, repeat purchases and delivery times.

Bronze and Silver are complete. Gold modelling and Power BI are next.

## Pipeline

```mermaid
flowchart LR
    A[9 Olist CSVs] --> B[Python ingestion]
    B --> C[(DuckDB Bronze)]
    C --> D[dbt Silver]
    D -.-> E[Gold models]
    E -.-> F[Quality checks and analysis]
    F -.-> G[Power BI]
```

Dashed lines show planned work. The original synthetic pipeline runs separately, so it remains possible to test the project without downloading Olist.

## Progress

| Milestone | Status | Notes |
| --- | --- | --- |
| M0: Synthetic pipeline | Done | [11 input rows, 5 models, 17 dbt tests and CSV export](docs/architecture.md#verified-synthetic-example-2026-10-25-local-execution) |
| M1: Data profiling | Done | [9 CSVs, 52 fields, key and relationship checks](docs/olist-m1-execution-notes.md) |
| M2: Bronze | Done | [9 tables, 1,550,922 rows, audited full refresh](docs/olist-m2-execution-notes.md) |
| M3: Silver | Done | [11 models, 56 data tests, 112,650 order items retained](docs/olist-m3-execution-notes.md) |
| M4: Gold | Planned | Facts, dimensions and sales metrics |
| M5: Testing and analysis | Planned | Reconciliation, CI and monthly sales variance |
| M6: Power BI | Planned | Report, findings and v1.0 release |

Full roadmap: [M0–M9](docs/portfolio-next-steps.md). Databricks, incremental loading and marketing funnel analysis are later extensions.

M3 was merged in [PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) on 11 November 2026. The local run passed 11 models and 56 tests (`PASS=67 WARN=0 ERROR=0`). The full-dataset counts above come from the recorded local runs.

[GitHub Actions](.github/workflows/dbt-silver.yml) builds the same Silver models using a small synthetic Olist fixture, then reruns the original sample pipeline. [Python unit tests](.github/workflows/unit-tests.yml) run separately. The original Olist CSVs are not used in CI.

## Run locally

### Synthetic demo

Install Docker Desktop or Docker Engine with Compose, then run from the repository root:

```bash
docker compose build
docker compose run --rm pipeline
docker compose run --rm pipeline python -m pytest -q
```

The default command runs `stg_sales+` and exports `data/processed/daily_sales.csv`. The DuckDB database is at `data/warehouse/sales.duckdb`.

### Olist data

Download the nine CSVs into `data/raw/olist/`. Rebuild the image after changing the code and disconnect DBeaver before running dbt against the same database.

```bash
docker compose build pipeline
docker compose run --rm pipeline python scripts/profile_olist.py
docker compose run --rm olist-ingestion
docker compose run --rm pipeline dbt build --project-dir dbt --profiles-dir . --select "stg_olist_*" "int_olist_*"
```

Ingestion checks headers and row widths, records checksums and row counts, and replaces the Bronze tables in one transaction. Silver casts fields, keeps the original order/item/payment/review grains and handles missing category translations and duplicate ZIP prefixes.

<details>
<summary>Run the synthetic demo with Conda instead</summary>

```bash
conda env create -f environment.yml
conda activate sales-analytics
python scripts/ingest_sales.py
dbt debug --project-dir dbt --profiles-dir .
dbt build --project-dir dbt --profiles-dir . --select stg_sales+
python scripts/export_gold.py
python -m pytest -q
```

</details>

## What's next

- Compare merchandise sales across months and identify changes in order volume and basket value.
- Look at which categories and sellers contribute to sales, how often customers buy again, and how late deliveries relate to reviews.
- Reconcile merchandise and freight amounts with recorded payments before building the dashboard.

See [business questions](docs/business_requirements.md) and [draft KPI definitions](docs/metric_definitions.md) for the proposed calculations. Olist does not provide enough information to calculate net revenue or profit.

## Documentation

- [Architecture and design decisions](docs/architecture.md)
- [Source profiling](docs/olist_profiling.md) and [data dictionary](docs/olist_data_dictionary.md)
- [Milestone plan](docs/portfolio-next-steps.md)

Raw CSVs and generated databases are kept out of Git. CI uses its own database at `data/ci/sales.duckdb`. Gold, Power BI and production scheduling are not implemented yet. Check the source licence before sharing report data.
