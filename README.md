# End-to-End Sales Analytics Pipeline

> **M0–M3 implemented and verified; M4 Gold, M5 expanded quality/analysis and M6 Power BI are planned.** A reproducible local ELT portfolio using Python, DuckDB, SQL, dbt Core, Docker Compose, pytest and GitHub Actions.

## Purpose

Transform historical e-commerce data into traceable, tested models for analysing sales performance, product/seller contribution, purchase behaviour and delivery experience. This is a portfolio proof of concept, not a client engagement or production deployment.

The original 11-row synthetic demonstration remains a separate regression baseline. The Olist path uses nine source CSVs from the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), stored locally and excluded from Git and Docker build context.

## Verified capabilities

| Milestone | Evidence and status |
| --- | --- |
| M0 — Synthetic baseline | Completed 2026-10-25: 11 synthetic input rows, 5 dbt models + 17 tests (`PASS=22 WARN=0 ERROR=0`), local CSV export and 11 pytest tests. [Verified sample outputs](docs/architecture.md#verified-synthetic-example-2026-10-25-local-execution). |
| M1 — Source profiling | Completed 2026-10-25–26: locally profiled nine CSVs (52 fields); documented keys, nulls and relationship exceptions; [PR #1 merged](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/1). [Execution evidence](docs/olist-m1-execution-notes.md). |
| M2 — Bronze ingestion | Completed 2026-11-04: transactional, audited full refresh (two local runs, nine tables, 1,550,922 rows reconciled); 17 local pytest tests. [Execution evidence](docs/olist-m2-execution-notes.md). |
| M3 — Silver transformations | Completed 2026-11-11: 9 staging views + 2 intermediate models and 56 dbt tests (`PASS=67 WARN=0 ERROR=0`); owner-reported full-data reconciliation of 1,550,922 rows, 19,015 unique ZIP prefixes and all 112,650 order-item keys preserved in audited joins. [PR #4 merged](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4); [execution evidence](docs/olist-m3-execution-notes.md). |

**Evidence boundary:** Full original Olist runs and reconciliations are owner-reported local evidence. [GitHub Actions](.github/workflows/dbt-silver.yml) runs an isolated **small synthetic Olist fixture** (11 Silver models + 56 tests, grain/mapping checks) plus the original 5-model/17-test synthetic regression/export. The separate [Python workflow](.github/workflows/unit-tests.yml) ran 17 pytest tests at M3. M1–M2 GitHub CI covered Python tests only; it did not run full dbt/Olist data. No full original Olist CSVs are processed by hosted CI.

## Architecture

```mermaid
flowchart LR
    A[9 Olist local CSVs] --> B[Audited Python ingestion]
    B --> C[(DuckDB Bronze)]
    C --> D[dbt Silver: typed models and safe lookups]
    D -. Planned .-> E[Gold dimensional models and KPIs]
    E -. Planned .-> F[Quality gates and variance analysis]
    F -. Planned .-> G[Power BI and business insights]
```

Solid arrows indicate implemented Olist processing; dashed arrows indicate planned extensions. The separate synthetic pipeline runs through its own marts and CSV export. See [architecture and technical choices](docs/architecture.md) for grains, isolation, regression outputs and limitations.

## Business questions and roadmap

- What explains observed GMV movement across comparable periods (order volume vs basket value)?
- Which categories and sellers contribute to performance changes?
- What is the observed repeat-purchase rate, and how do delivery and review measures vary by order cohort?
- How do recorded payments and freight compare with item GMV on matched orders?

These are [proposed business requirements](docs/business_requirements.md), not findings. The [draft metric contract](docs/metric_definitions.md) specifies BRL, purchase periods, eligible order populations, fact grains, formulas and validation. Item GMV is not net revenue or profit.

| Next milestone | Planned outcome | Status |
| --- | --- | --- |
| M4 | Olist Gold facts/dimensions, KPI contract and reconciliation | Planned |
| M5 | Extended fixture CI, quality certification and business variance analysis | Planned |
| M6 | Three Power BI pages, evidence-based insights and portfolio v1.0 | Planned |
| M7–M9 | Marketing funnel (optional), Databricks/Delta Lake, incremental processing and benchmarking | Future extensions |

See the [canonical milestone tracker](docs/portfolio-next-steps.md) for tasks, dependencies, estimates and acceptance gates. M4–M6 have no implementation or verified analytical results yet.

## Run locally

### Docker Compose (synthetic regression)

Requires Docker Desktop or Docker Engine with Compose. From the repository root:

```bash
docker compose build
docker compose run --rm pipeline
docker compose run --rm pipeline python -m pytest -q
```

The default command runs only `stg_sales+` and the synthetic CSV export, so it does not need Olist files. Outputs: `data/warehouse/sales.duckdb` and `data/processed/daily_sales.csv` (ignored). To inspect on Windows: `Import-Csv .\data\processed\daily_sales.csv | Format-Table -AutoSize`.

### Olist Bronze and Silver (local original CSVs)

Acquire the nine original files from the attributed dataset and keep them in ignored `data/raw/olist/`. Rebuild the image after modifying local project code; disconnect DBeaver or other DuckDB clients before writing to the warehouse.

```bash
docker compose build pipeline
docker compose run --rm pipeline python scripts/profile_olist.py
docker compose run --rm olist-ingestion
docker compose run --rm pipeline dbt build --project-dir dbt --profiles-dir . --select "stg_olist_*" "int_olist_*"
```

The loader checks all headers/row widths, records run ID, UTC timestamp, filename, SHA256 and reconciled counts, and atomically replaces Bronze tables on success (rollback on failure). Per-file hashes were captured/rechecked during M2; a separate M1-vs-M2 hash comparison was not supplied. M3 preserves item, payment and review grains and flags category/ZIP exceptions. See [source profiling](docs/olist_profiling.md), [data dictionary](docs/olist_data_dictionary.md) and milestone evidence above for details.

<details>
<summary>Alternative: local Conda synthetic pipeline</summary>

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

## Limitations and repository guide

- Original Olist data and generated warehouse are local-only. The fixture seeder uses `data/ci/sales.duckdb` and the workflow overrides `DBT_DUCKDB_PATH` only for Olist fixture validation; never point fixtures at the full-data warehouse.
- Gold Olist models, reconciled Olist business KPIs, Power BI, incremental processing, monitoring and Databricks are not implemented. Synthetic Gold/export is not an Olist report.
- Retained category mapping gaps, unmatched ZIPs and delivery-status anomalies require explicit Gold rules; the historical data does not establish profitability, causal uplift or live operations.
- Confirm the current source licence/redistribution terms before publishing derived data or report contents; never commit original raw files or credentials.

| Path | Purpose |
| --- | --- |
| `scripts/` and `src/` | Ingestion, profiling, validation, fixtures and synthetic export |
| `dbt/models/staging/olist/`, `dbt/models/intermediate/olist/` | Implemented Olist Silver |
| `dbt/models/marts/` | Original synthetic marts only |
| `tests/`, `.github/workflows/` | Python and dbt fixture CI |
| [docs/portfolio-next-steps.md](docs/portfolio-next-steps.md) | Canonical task tracker |
| [docs/architecture.md](docs/architecture.md) | Technical architecture and historical regression evidence |
| [docs/business_requirements.md](docs/business_requirements.md), [docs/metric_definitions.md](docs/metric_definitions.md) | Draft contracts for upcoming M4–M6 |
