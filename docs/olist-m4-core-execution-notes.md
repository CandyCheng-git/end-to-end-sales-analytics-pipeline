# M4 core Gold execution notes

> Historical core-only run. Its target deferral was superseded by the user-approved fixed-snapshot scope on 2026-12-20. See the [target execution notes](olist-m4-target-execution-notes.md) for the subsequent M4 work and retained coverage limitations.

Implemented and checked on 2026-12-20 on `codex/m4-core-gold`, starting from `main@29bfe093bcc5ff3cce128350a493303422b2504c`. M4 is **In Progress**. Official target generation, target seed/manifest and the performance mart are deferred until coverage is confirmed and report periods are locked. No official target window was selected.

## Implemented scope

Eight core models follow the [readiness checklist](olist-m4-readiness.md), [design](olist-m4-design-plan.md) and [metric contract](metric_definitions.md):

- `dim_olist_date`: contiguous source purchase-date range, using source calendar dates.
- `dim_olist_products`: all products, original category keys, English labels and mapping status. `__missing_category__` is reserved; source collisions fail.
- `int_olist_order_items_by_order` and `int_olist_payments_by_order`: independent child summaries. Recorded payment amounts are not multiplied by installments. A NULL amount in a present side cannot become a partial successful sum.
- `fct_olist_orders` and `fct_olist_order_items`: all statuses, natural keys and source amounts. Missing child counts are zero, amounts remain NULL and presence flags distinguish missing from zero.
- `audit_olist_order_reconciliation`: union of order/item/payment keys, orphan flags, both sides' amounts, signed/absolute differences and missing-side classifications. Invalid present amounts have an `invalid_amount` diagnostic; quality checks still fail the build.
- `mart_olist_monthly_category_actuals`: delivered items only, by purchase month and original category key; GMV, freight, item count and distinct category orders.

Physical relations use `analytics`, consistent with `profiles.yml`. Core models and tests carry `olist_core` tags. No customer/seller dimensions, payment fact, target/performance models or BI outputs were added. The date dimension must later extend through every official target-month day.

Delivered orders without items remain in the order fact. Count `delivered_orders_without_items` from delivered orders where `not has_items`; calculate delivered AOV from total delivered item GMV divided by all delivered orders in the same window. Category distinct-order counts cannot be summed to obtain that denominator.

## Tests and local execution

The existing Docker image ran with network disabled: Python 3.12.16, DuckDB 1.5.6, dbt Core 1.12.8 and dbt-duckdb 1.12.0. Commands below ran inside that environment from the repository root. CI uses the dependency versions pinned in its workflow; local results do not claim a new remote CI result.

```bash
python scripts/ci_olist_fixtures.py seed
DBT_DUCKDB_PATH=data/ci/sales.duckdb dbt build --project-dir dbt --profiles-dir . --indirect-selection cautious --select "stg_olist_*" "int_olist_*"
python scripts/ci_olist_fixtures.py check
python scripts/ci_olist_gold_fixtures.py seed
DBT_DUCKDB_PATH=data/ci/sales.duckdb dbt build --project-dir dbt --profiles-dir . --indirect-selection cautious --select "stg_olist_*" "int_olist_*" tag:olist_core
python scripts/ci_olist_gold_fixtures.py check
python scripts/ci_olist_gold_fixtures.py reject
DBT_DUCKDB_PATH=data/ci/sales.duckdb dbt test --project-dir dbt --profiles-dir . --indirect-selection cautious --select "stg_olist_*" "int_olist_*" tag:olist_core
python -m compileall -q scripts src tests
python -m pytest -q
```

| Check | Observed result |
| --- | --- |
| Extended fixture build | 19 models, 118 data tests and 5 unit tests; `PASS=142 WARN=0 ERROR=0` |
| Independent fixture amounts | Nine orders/eight items; every order and month/category matched Python decimal sums from source tuples |
| Deliberate rejection | Eight cases rejected: blank/negative price, malformed freight, missing product, negative payment, invalid purchase timestamp, reserved category collision and orphan item |
| Tests after restoring invalid fixtures | `PASS=123 WARN=0 ERROR=0`; all mutation cases restore Bronze in a `finally` block |
| Python suite | 32 passed; Python sources compiled |
| Synthetic regression | `PASS=22 WARN=0 ERROR=0`, with a nonempty daily-sales CSV in temporary container storage |

Data tests compare both directions with `EXCEPT ALL`, including multiplicity, keys and amounts. Independent Silver aggregation checks order facts, audit sides and every monthly actual cell. Unit tests cover orphan retention without disabling Silver relationships, missing sides versus zero payments, empty/leap-day calendars and NULL-safe summaries. Fixtures also cover canceled/shipped orders, missing/untranslated categories, multiple products per category and purchase dates crossing month boundaries independently of delivery dates.

The first local Silver-only build exposed eager indirect test selection: Gold checks ran before their relations existed. `--indirect-selection cautious` now includes a data test only when all its parents are selected. The extended CI build explicitly selects `tag:olist_core`, followed by independent checks and rejection cases. Python and `stg_sales+` regression checks remain.

## Full-source check on an isolated copy

The original local warehouse was copied to `data/ci/m4-core-full/sales.duckdb`; ingestion was not rerun. The existing Bronze source configuration names catalog `sales`, so the copy must retain the filename `sales.duckdb`. An initial differently named copy failed with `Catalog "sales" does not exist`; retaining the basename resolved that configuration issue.

Using `DBT_DUCKDB_PATH=data/ci/m4-core-full/sales.duckdb`, the same full Silver/core selector built 19 models and ran 118 data tests plus 5 unit tests: `PASS=142 WARN=0 ERROR=0`. An independent Python CSV calculation then checked every order, item and audit row, plus every observed purchase-month/category cell, against that copy.

| Full-period check | Observed result |
| --- | ---: |
| Nine original source files | Hashes/bytes/counts matched the historical baseline; 1,550,922 rows |
| Order fact / item fact / audit | 99,441 / 112,650 / 99,441 rows, independently matched to CSV |
| Monthly category actuals | All 1,273 cells matched independent CSV decimal sums and counts |
| Delivered orders / items | 96,478 / 110,197 |
| Delivered GMV / freight | BRL 13,221,498.11 / 2,198,275.64 |
| Delivered orders with nonzero comparable differences / missing payments | 569 / 1, retained as source conditions |

Original warehouse SHA256 remained `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9`. Source CSVs, warehouse copies, calculation scripts, logs and generated outputs remain local. Full-data results are separate from fixture CI and do not certify coverage or final delivery status. These full-period amounts are not selected-period report KPIs.

## Remaining acceptance

Core results can be reviewed with these limitations. M4 is not complete: confirm extraction/as-of evidence, upstream completeness and order maturity; lock the six covered months; implement the official generator/seed/manifest, target-month calendar extension and performance mart; then test missing/zero targets, coverage flags, gaps, achievement and shortfall/offset bridges. M5 exports/reruns and M6 Power BI acceptance remain planned.
