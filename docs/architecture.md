# Architecture and technical choices

## Implemented Olist path (M1–M3) and proposed extensions (M4–M6)

The project has two separate data paths: the original synthetic regression pipeline (below) and the historical Olist pipeline. Solid arrows show implemented Olist processing; dashed arrows show unimplemented Gold/BI extensions.

```mermaid
flowchart LR
    A[9 local Olist CSVs] --> B[Python M2 audited full refresh]
    B --> C[(DuckDB Bronze: 9 VARCHAR tables)]
    C --> D[dbt Silver: 9 typed staging views]
    D --> E[ZIP lookup: one row per prefix]
    D --> F[Product enrichment: one row per product]
    D -.-> G[M4 planned: separate order, item and payment facts]
    E -.-> G
    F -.-> G
    G -.-> H[M4 planned: dimensions and daily sales mart]
    G -.-> I[M5 planned: quality and analysis]
    H -.-> I
    I -.-> J[M6 planned: exports and Power BI]
```

| Component | Status | Design |
| --- | --- | --- |
| Local input | Implemented | Nine original Olist CSVs in ignored `data/raw/olist/`; attribution and profiling in [M1 notes](olist-m1-execution-notes.md). |
| Bronze | Implemented | `scripts/ingest_olist.py` validates exact headers and row widths, loads nine raw VARCHAR tables in a transaction, captures per-source checksum/counts in `bronze.olist_ingestion_audit`. Full refresh, not incremental; see [M2 notes](olist-m2-execution-notes.md). |
| Silver | Implemented | `dbt/models/staging/olist/` contains nine typed views; `dbt/models/intermediate/olist/` contains the ZIP-prefix table and product-enrichment view. Preserve item, order, payment and review grains and optional exceptions. |
| Gold | Planned M4 | Dedicated Olist marts; separate fact grains, one-row/order item/payment/review summaries, conformed date/customer/product/seller dimensions and eligible daily metrics. See [proposed model grains and KPI contract](metric_definitions.md#proposed-gold-grain-and-relationships). |
| Quality and analysis | M3 implemented; M4/M5 extensions planned | Existing Python and dbt fixture tests; future Gold reconciliation, fixture assertions, full-data checks and validated variance analysis. |
| Consumption | Planned M6 | Validated extracts or verified connection, one-to-many Power BI relationships and DAX measures at the correct grain. Three report pages defined in [business requirements](business_requirements.md). |
| Cloud/scale | Planned extensions | Databricks/Delta Lake, incremental loads, monitoring and production orchestration are not implemented. |

The default local warehouse is `data/warehouse/sales.duckdb` (ignored). The dbt profile defaults to schema `analytics`; planned Olist-specific model names avoid collisions with existing synthetic marts. No new schema layout, fact model or BI connection is claimed as implemented.

### Grain safeguards and proposed Gold joins

Items use (order_id, order_item_id), payments use (order_id, payment_sequential), reviews use (review_id, order_id), and orders use order_id. Geolocation aggregates to one representative row per ZIP prefix; category enrichment retains products and mapping status. Use `customer_unique_id` for identity; order-linked geography remains at the order grain.

In Gold, aggregate each child independently to one row per order **before** joining to an order-grain fact. Keep full item/payment facts separate. Joining raw items to payments or reviews would multiply rows and money. Prevent copying whole-order money or experience metrics into item-level facts. Use dimension-to-fact, single-direction BI filtering and slice only compatible metrics. Retain unmatched optional keys as explicit exceptions rather than dropping transactions. Planned joins and eligibility rules are defined in the [metric contract](metric_definitions.md).

The [M3 evidence](olist-m3-execution-notes.md) records owner-supplied full-data Bronze/Silver reconciliation (1,550,922 rows across nine sources), 11 models and 56 tests, 112,650 preserved order-item keys and retained anomalies. [PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) delivered the code and fixture CI.

### CI and data isolation

[Python unit tests](../.github/workflows/unit-tests.yml) and [dbt Silver fixture validation](../.github/workflows/dbt-silver.yml) are implemented. `scripts/ci_olist_fixtures.py` seeds a small synthetic nine-table Olist fixture under ignored `data/ci/sales.duckdb`. CI points dbt at that file via `DBT_DUCKDB_PATH` for Olist; the separate synthetic regression uses the default warehouse. This does not access or validate the full historical CSVs.

M4/M5 will extend the fixture tests with Gold grain, KPI and failure-case assertions while independently checking full original data locally. The [milestone tracker](portfolio-next-steps.md) is the authority for acceptance gates.

## Implemented synthetic regression path (M0)

1. **Input:** Versioned synthetic CSV order-line events in `data/raw/sample_sales.csv`.
2. **Validation/Bronze:** Reject missing identifiers, invalid ISO dates, invalid quantity/price or unsupported status; replace `bronze.raw_sales` with validated raw text on every run.
3. **Staging:** `stg_sales` uses row_number partitioned by (order_id, line_id) to keep the latest update, cast fields and create a deterministic line key.
4. **Marts:** `fct_sales` preserves all statuses; `dim_customers` and `dim_products` illustrate current-state dimensions; `daily_sales` sums Completed order lines only (quantity × unit_price).
5. **Quality/export:** dbt generic tests and Python input validation tests; `scripts/export_gold.py` writes `data/processed/daily_sales.csv` from `analytics.daily_sales`. CSV is BI-ready for the synthetic demo; no report exists.

The default Docker Compose pipeline explicitly selects `stg_sales+`, independently of original Olist files. The synthetic output is **not** an Olist KPI.

### Verified synthetic example (2026-10-25 local execution)

Windows Docker Desktop built the image with Python 3.12.15, dbt Core 1.12.6 and dbt-duckdb 1.11.0. Ingested 11 synthetic rows; 5 models (1 view and 4 tables), 17 dbt tests (`PASS=22 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=22`), 11 pytest tests and CSV export passed. A prior dbt CLI argument error was corrected in Compose; generic test declarations used `arguments` and the subsequent run showed no deprecation warnings. Later M2/M3 runs had broader test coverage (see their closeout notes).

| Date | Completed orders | Units sold | Gross sales (synthetic) |
| --- | ---: | ---: | ---: |
| 2026-09-01 | 2 | 6 | 190.30 |
| 2026-09-02 | 1 | 4 | 74.00 |
| 2026-09-03 | 2 | 4 | 147.80 |
| 2026-09-04 | 1 | 6 | 142.40 |

These observed exported rows were verified against the included synthetic data after retaining the latest line versions and excluding Cancelled/Returned lines. No taxes, shipping, discounts, refunds or FX are modelled. The amounts are not net revenue.

### Assumptions and known gaps

- Equal `source_updated_at` timestamps for two versions of the same order line would produce nondeterministic selection; production needs a durable event sequence.
- Sample dimensions use max(customer_name) and max(product_name) for lookup names, not SCD Type 2. Sample attributes are consistent.
- Fixed synthetic input, no live API ingestion; `requests` is reserved for potential future API ingestion.
- Local DuckDB is a warehouse analogue; execution is manual/Compose, without scheduling, retry or production orchestration.
- Raw Olist files, generated warehouse and report data remain local. Recheck licence/redistribution permissions before release.

The project is a local proof of concept, with inspectable transformations, grain, lineage and evidence; future business insights must be demonstrated on validated historical data rather than assumed.
