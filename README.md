# End-to-End Sales Analytics Pipeline

A local sales analytics project built with Python, DuckDB, dbt Core and Docker Compose. It loads nine Olist CSV sources, builds typed Silver models, checks the data and compares category GMV under simulated sales targets.

An 11-row synthetic sales pipeline also runs without the Olist download. It produces a daily-sales CSV and serves as the regression baseline.

## What works

| Component | Current state |
| --- | --- |
| Synthetic example | CSV validation, Bronze ingestion, deduplication, five dbt models and daily-sales export |
| Olist Bronze | Audited, transactional full refresh of nine sources |
| Olist Silver | Nine staging views and two intermediate models for ZIP aggregation and product-category mapping |
| Olist core Gold | Date/product dimensions, item/payment summaries, order/item facts, reconciliation audit and monthly category actuals |
| Target sensitivity | Read-only CLI comparing 0%, 5% and 10% uplifts, with CSV reconciliation, category shortfalls and rank changes |
| Validation | Python tests and dbt fixture builds in GitHub Actions; full-source checks run locally |
| Olist targets | Fixed-snapshot generator, simulated target/month seeds, category performance and comparison totals |
| Olist M5 run | One ingestion-to-export entry point, independent reconciliation and atomic release pointer |
| Next work | One Power BI page |

M4 includes fixed-snapshot simulated targets and performance; M5 adds checked exports and a repeatable run. Baseline is February–April 2018; evaluation is May–July. Upstream completeness and final delivery outcomes remain unverified. See the [M4 evidence](docs/olist-m4-target-execution-notes.md) and [M5 run guide and evidence](docs/olist-m5-execution-notes.md). Power BI remains M6.

## Data and business question

The Olist path uses the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Original CSVs, warehouses and generated outputs stay local and are excluded from Git and Docker builds. Acquire the dataset separately and check its terms before redistributing data or charts. The included synthetic sample contains no client or employer data.

The planned v1.0 report asks: which product categories fall below target, how large are the shortfalls, and where should a sales manager investigate first?

Actuals are delivered-only item GMV in BRL, excluding freight, attributed to purchase month. GMV is not platform revenue or profit. Targets use the declared three-month snapshot average, with a clearly labelled simulated uplift; 5% is an assumption, not a forecast or a promised sales improvement. Shortfall identifies below-target amounts, not their causes or recoverable revenue. The [metric definitions](docs/metric_definitions.md) cover missing/zero targets, coverage and totals.

## Architecture

```mermaid
flowchart LR
    A[9 local Olist CSVs] --> B[Python ingestion and audit]
    B --> C[(DuckDB Bronze)]
    C --> D[dbt Silver: 11 models]
    D --> E[Read-only target sensitivity]
    E --> F[Local CSV and JSON results]
    D --> G[Olist core Gold]
    G --> T[Fixed-snapshot simulated targets and performance]
    T --> X[M5 checked export release]
    X -. Planned M6 .-> H[One-page Power BI]
```

Items, payments and reviews retain separate grains. ZIP observations are aggregated before joining. The sensitivity script checks Silver monthly amounts against an independent calculation from the original CSVs and leaves the warehouse unchanged. See the [architecture notes](docs/architecture.md).

## Run the synthetic example

Run commands from the repository root. Docker requires a running Linux engine. No Olist files are needed for this example.

```powershell
docker compose build pipeline
docker compose run --rm pipeline
```

The default `pipeline` service runs synthetic ingestion, `dbt build --select stg_sales+` and export. The `./data:/app/data` mount keeps the warehouse at `data/warehouse/sales.duckdb` and the export at `data/processed/daily_sales.csv` on the host.

Alternatively, use the Conda environment defined in this repository:

```bash
conda env create -f environment.yml
conda activate sales-analytics
python scripts/ingest_sales.py
dbt debug --project-dir dbt --profiles-dir .
dbt build --project-dir dbt --profiles-dir . --select stg_sales+
python scripts/export_gold.py
python -m pytest -q
```

Ingestion replaces Bronze data on rerun. These are manual full-refresh workflows, not scheduled or incremental jobs. Close competing DuckDB writers, such as a GUI connection, before running against the same warehouse.

The synthetic fact keeps the latest `source_updated_at` per `(order_id, line_id)`. `line_amount = quantity × unit_price`; daily sales include `Completed` lines only. Cancelled and returned lines stay in the fact. Dimensions hold current sample attributes rather than SCD history; taxes, discounts, freight, currency conversion and refunds are not modelled in this example.

## Load Olist and build Silver

Place the nine original CSVs in `data/raw/olist/`. The [data dictionary](docs/olist_data_dictionary.md) lists filenames, fields and keys. To profile without loading them:

```powershell
docker compose run --rm --build pipeline python scripts/profile_olist.py
```

To ingest and build Silver:

```powershell
docker compose build
docker compose run --rm olist-ingestion
docker compose run --rm pipeline dbt build --project-dir dbt --profiles-dir . --select "stg_olist_*" "int_olist_*"
```

The loader validates all 52 source column names and CSV row widths, then replaces nine all-`VARCHAR` Bronze tables and inserts audit records in one transaction. It records run ID, UTC time, source SHA256/bytes and reconciled row counts. A failed load rolls back; a rerun replaces source rows and keeps audit history.

Silver casts fields, preserves ZIP leading zeros, aggregates geolocation to one row per ZIP prefix and adds product category-mapping status. It retains missing categories, unmatched translations and source date/status exceptions. See the [profiling findings](docs/olist_profiling.md) and [M3 build notes](docs/olist-m3-execution-notes.md).

## Build fixed-snapshot M4 targets

The [M4 execution notes](docs/olist-m4-target-execution-notes.md) give the isolated full-data commands. The generator checks the pinned nine-file snapshot, successful Bronze load and independent Silver baseline before publishing a local bundle. dbt then builds the target seeds, performance and totals with `olist_core` / `olist_targets` selections.

Keep `DBT_OLIST_SEED_DIR` **relative to `dbt/`**, such as `../data/processed/olist/targets`. Absolute paths are rejected because dbt can overwrite them with compiled output. The repository's seed files contain headers only; they cannot pass target acceptance without a generated bundle. Full-data outputs stay local.

## Run Olist through checked exports

With the nine pinned CSVs in `data/raw/olist/`, run from the repository root:

```powershell
docker compose build pipeline
docker compose run --rm pipeline python scripts/run_olist.py
```

The entry point validates the snapshot lock, ingests into a new warehouse, builds Silver, generates/verifies simulated targets, seeds/builds Gold, independently reconciles original CSVs and reads back the exports. Any failure returns nonzero and keeps the previous publication. The existing `data/warehouse/sales.duckdb` is not used or changed by this command.

Resolve `data/processed/olist/m5/current.json` once per refresh, then read all files from that release's `exports/` directory: `performance.csv`, `dates.csv`, `categories.csv` and `quality_summary.csv`. BRL uses two decimals, ratios use 12 decimals, dates use ISO format and NULL is `\N`. The manifest records column contracts, checksums, source/target identity, run and limitations. See the [M5 guide](docs/olist-m5-execution-notes.md) for recovery, validation and refresh instructions.

## Compare simulated targets

After Olist Bronze and Silver are available, run the standalone sensitivity analysis:

```powershell
docker compose run --rm --build pipeline python scripts/analyze_olist_sensitivity.py `
  --evaluation-start 2018-05 `
  --coverage-note "Historical snapshot: Feb-Jul have daily activity; Aug tail and sparse Sep-Oct excluded. External source completeness and delivery-cohort finality unconfirmed." `
  --output-dir data/processed/olist/sensitivity-readme-run-1
```

This explicitly selects February–April 2018 as baseline and May–July as evaluation. The note describes the reviewed historical snapshot; assess other snapshots separately. A coverage note does not certify completeness or final delivery status. Missing source months and existing output directories are rejected, so use a new directory for each run.

The script computes each monthly category target once, sums monthly shortfalls for ranking and keeps cross-month net shortfall separate. New categories without targets remain visible but are excluded from matched achievement. Exports include rank comparisons, coverage diagnostics and a source/version/checksum manifest. Supplying this command overrides the service's default synthetic pipeline.

The [sensitivity guide](docs/olist-target-sensitivity.md) covers native Python, Docker, output fields and result comparison. Local Windows and Docker runs on 2026-12-19 matched all 12 scenario summaries, 864 category rows/ranks and 12 rank comparisons, with the warehouse hash unchanged. This is local evidence, separate from fixture CI.

## Tests and execution evidence

```powershell
docker compose run --rm --build pipeline python -m pytest -q
```

Or run `python -m pytest -q` in the project environment.

| GitHub check on merged main (2026-12-19) | Result |
| --- | --- |
| [Python unit tests](.github/workflows/unit-tests.yml) | 32 passed, including 15 sensitivity tests |
| [Olist Silver fixture build](.github/workflows/dbt-silver.yml) | 11 models + 56 dbt data tests; `PASS=67 WARN=0 ERROR=0`, followed by grain/mapping checks |
| Synthetic regression in the dbt workflow | 5 models + 17 data tests; `PASS=22 WARN=0 ERROR=0`, with CSV export |

CI creates synthetic Olist fixtures in `data/ci/sales.duckdb` and sets `DBT_DUCKDB_PATH` for that build. The fixture seeder must not write to the full local warehouse. CI does not download or validate the original Olist CSVs.

The workflow also builds Gold and fixed-snapshot targets/performance, checks independent fixture amounts and exercises rejection cases. M5 fixture acceptance runs the single entry point twice, verifies export identity and rejects bad inputs and corrupted exports/Gold. The [M4 target notes](docs/olist-m4-target-execution-notes.md) and [M5 evidence](docs/olist-m5-execution-notes.md) record local results separately from the historical main CI table above.

Recorded full-data local runs include:

- [M1, 2026-10-25–26](docs/olist-m1-execution-notes.md): nine files profiled, all 52 column names checked; synthetic regression passed after merge.
- [M2, 2026-11-04](docs/olist-m2-execution-notes.md): two nine-table full refreshes, each 1,550,922 rows, with matching audit totals and passing regression.
- [M3, 2026-11-11](docs/olist-m3-execution-notes.md): Bronze/Silver counts reconciled at 1,550,922 rows; 19,015 ZIP prefixes and 32,951 products retained; the audited join kept all 112,650 item keys. Builds returned `PASS=67` and synthetic `PASS=22`.

The original synthetic Docker run on 2026-10-25 used Python 3.12.15, dbt Core 1.12.6 and dbt-duckdb 1.11.0. It loaded 11 input rows, built five models, passed 17 dbt tests and 11 Python tests, and produced these checked daily results:

| Date | Completed orders | Units sold | Gross sales |
| --- | ---: | ---: | ---: |
| 2026-09-01 | 2 | 6 | 190.30 |
| 2026-09-02 | 1 | 4 | 74.00 |
| 2026-09-03 | 2 | 4 | 147.80 |
| 2026-09-04 | 1 | 6 | 142.40 |

These are synthetic sample values. The CSV can be imported into Power BI; a report has not yet been built.

## Next milestones

| Milestone | Status and scope |
| --- | --- |
| M0–M3 | Complete: synthetic baseline, source profiling, Bronze and Silver |
| M4 | Verified under the fixed-snapshot scope; see execution evidence |
| M5 | Implemented: repeatable Olist run, checked exports and publication gates; see local execution evidence |
| M6 | Planned: one Power BI page, three findings and a three-minute demo, after M4/M5 acceptance |
| M7–M9 | Deferred: marketing funnel, Databricks/Delta, incremental processing and benchmarks |

The planned report will show Actual GMV, Target, Gap and Achievement by full purchase month and category. Reviews, repeat/retention, delivery and seller analysis, extra BI pages and a separate payment fact are deferred. Targets describe the pinned historical snapshot and remain labelled simulated. BI measures and the report need M6 acceptance.

Use the [delivery plan](docs/portfolio-next-steps.md), [Gold design](docs/olist-m4-design-plan.md) and [metric definitions](docs/metric_definitions.md) for that work. The [historical Silver preflight](docs/olist-m4-preflight-notes.md) is a reference snapshot, not Gold acceptance.

## Repository map

- `scripts/`: synthetic/Olist ingestion, source profiling, fixture generation, export and sensitivity analysis.
- `dbt/models/staging/` and `dbt/models/intermediate/olist/`: source typing and Olist enrichment.
- `dbt/models/marts/`: synthetic and Olist Gold; `dbt/tests/` holds independent reconciliation and target contract checks.
- `tests/`: Python validation, ingestion, target generation and sensitivity tests using generated fixtures.
- `docs/`: architecture, source definitions, execution records, analysis usage and delivery plans.
- `compose.yaml`, `Dockerfile`, `environment.yml`, `profiles.yml`: local execution configuration.

There is no production deployment, monitoring or automated scheduling. Source coverage, order maturity, seasonality and classification quality limit interpretation. GMV-only targets cannot establish price-volume-mix causes or prove a sales improvement.
