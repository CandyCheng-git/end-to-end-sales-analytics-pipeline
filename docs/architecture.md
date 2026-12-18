# Architecture and technical choices

## Olist pipeline

The Olist pipeline and the original synthetic demo run separately. Dashed arrows show planned work.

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

### Bronze and Silver

- `scripts/ingest_olist.py` validates the nine local CSVs against their headers and row widths, then loads nine VARCHAR tables in one transaction. It records checksums and counts in `bronze.olist_ingestion_audit`. This is a full refresh. See [M1 notes](olist-m1-execution-notes.md) and [M2 notes](olist-m2-execution-notes.md).
- `dbt/models/staging/olist/` contains nine typed staging views. `dbt/models/intermediate/olist/` contains the ZIP-prefix lookup table and product category enrichment view.
- The local database is `data/warehouse/sales.duckdb`; dbt uses the `analytics` schema.

### Gold design (planned)

Olist items use (order_id, order_item_id), payments use (order_id, payment_sequential), reviews use (review_id, order_id), and orders use order_id. ZIP records are aggregated to one row per prefix. Use `customer_unique_id` for customer identity; retain order-linked geography on the order fact.

An order can have several items, payments and reviews. Joining these directly would multiply rows and money. Build separate item/payment facts and aggregate each child to one row per order before joining to orders. Keep unmatched optional keys and category mapping status rather than dropping rows. Use Olist-specific model names to avoid clashing with the synthetic marts.

See the [planned facts, dimensions and metrics](metric_definitions.md#proposed-gold-grain-and-relationships). Power BI will use validated extracts or a verified connection, single-direction dimension-to-fact relationships and measures at the intended grain. The report pages are outlined in [business questions](business_requirements.md).

### Testing

The [M3 notes](olist-m3-execution-notes.md) record the local full-data check: 1,550,922 Bronze/Silver rows across nine sources, 11 models, 56 tests and all 112,650 order-item keys retained. [PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) contains the Silver implementation and fixture CI.

[Python tests](../.github/workflows/unit-tests.yml) run separately. [dbt CI](../.github/workflows/dbt-silver.yml) uses `scripts/ci_olist_fixtures.py` to populate `data/ci/sales.duckdb`, setting `DBT_DUCKDB_PATH` for the Olist build. The synthetic demo uses the default database. Neither CI job uses the full historical Olist CSVs.

M4–M5 will add Gold checks, local reconciliation and variance analysis. See the [milestone plan](portfolio-next-steps.md).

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

Databricks, incremental loading, monitoring and production orchestration are future work.
