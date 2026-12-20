# M4 readiness and implementation checklist

> Historical review: the coverage gate and proposed commands below describe the 2026-12-19 scope. On 2026-12-20 the user accepted a fixed historical snapshot with simulated targets. The revised [metric contract](metric_definitions.md) and [target execution notes](olist-m4-target-execution-notes.md) govern that work; upstream coverage remains unconfirmed.

Reviewed on 2026-12-19 against `main@11facb9f5aacb1db81800aae4f99e2338376f1e2`, after PRs #7–#9 merged. This is a historical input check and work plan. At that review Gold implementation had not started. M4 is now In Progress; the [2026-12-20 core execution notes](olist-m4-core-execution-notes.md) record the implemented subset and current checks. Official targets remain blocked on confirmed coverage.

**Core Gold work can start. Official target generation must wait for confirmed source coverage and agreed report periods.** The [model design](olist-m4-design-plan.md) and [metric contract](metric_definitions.md) agree on grains, amounts, missing values and target rules. No metric change is needed to begin the dimensions, summaries, facts, audit and monthly actuals.

## What was checked

| Check | Result |
| --- | --- |
| Git | Local and remote main matched `11facb9`; no tracked local changes before this review |
| Merged-main CI | [Python](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/actions/runs/50458647270): 32 tests passed. [dbt](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/actions/runs/50458647256): Silver `PASS=67`, synthetic `PASS=22`, both with zero warnings/errors |
| Source snapshot | All nine CSVs parsed with their expected headers; hashes and byte sizes matched both the latest ingestion audits and the [historical baseline](m4-silver-baseline.json) |
| Counts | 1,550,922 source rows in total; each source count matched its audited, Bronze and Silver counts |
| Keys and joins | Order, item, payment and enriched-product keys were unique and non-null; joining items to orders, products and sellers retained 112,650 rows and item keys, with no missing parents or invalid checked amounts/purchase dates |
| Independent amount check | A separate CSV calculation matched Silver delivered GMV, freight and item counts for every observed purchase month |
| Warehouse | Read-only queries; SHA256 before/after remained `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9` |
| Environment | Docker engine available; existing image started without network access. Image runtime: Python 3.12.16, DuckDB 1.5.6, dbt Core 1.12.8 / dbt-duckdb 1.12.0. Native read-only check: Python 3.12.15 / DuckDB 1.5.6 |
| Gold inventory | None of the ten planned relations exists in the checked warehouse; no Olist Gold models, official target generator or target seed is implemented on the reviewed main |

Full-period delivered totals were independently rechecked: 96,478 orders, 110,197 items, GMV BRL 13,221,498.11 and freight BRL 2,198,275.64. The reconciliation status breakdown matched the historical baseline, including 569 delivered orders with nonzero comparable differences and one missing payment. These are source checks, not selected-period KPIs or Gold acceptance results.

This review did not rerun ingestion, dbt builds, pytest, exports or the sensitivity scenarios. CI results above belong to the exact reviewed main commit. Runtime availability does not establish that a future Gold build will pass; record actual package versions for that build. Local evidence and original data stay outside Git.

## Coverage gate

The standalone sensitivity analysis used February–April 2018 as baseline and May–July as evaluation. Its explicit coverage note supports exploratory comparison only. It does not certify that these are the last eligible full months under the official contract.

Before generating official targets:

1. Record the snapshot's source, extraction/as-of evidence, successful load and month-level coverage assessment. Address upstream omissions, boundary truncation and whether recent orders have reached a final status. Daily activity and matching file hashes cannot establish these facts alone.
2. Identify the last three consecutive full months with confirmed coverage, then the immediately preceding three covered full months. Record which boundary months were excluded and why. Do not choose periods after inspecting the resulting gaps or ranks.
3. Lock those periods and the coverage evidence in the generator manifest. If coverage cannot be confirmed, keep official generation blocked; do not replace the requirement with a free-text assumption or silently choose another period.

Core models and synthetic Gold tests can proceed while this remains unresolved. Mark full-data target/performance acceptance as pending until the gate passes. Keep the existing 5% uplift as a labelled simulation assumption; it is not validated by the sensitivity study.

## Model work, in dependency order

The table below is the original planned inventory; see the core execution notes for implementation status. Keep natural keys and full refresh. Existing `stg_olist_*` and `int_olist_products_enriched` provide the inputs; preserve the synthetic sales models.

| Order | Model and grain | Required behaviour |
| --- | --- | --- |
| 1 | `dim_olist_date`: one date | Cover all source purchase dates; extend through every day of the eventual target months. Use source calendar dates, without Sydney conversion |
| 1 | `dim_olist_products`: one `product_id` | Retain every product, original category key, English label and mapping status. Reserve a missing-category key and fail on collisions |
| 2 | `int_olist_order_items_by_order`: one `order_id` | Count item rows; sum item prices and freight separately |
| 2 | `int_olist_payments_by_order`: one `order_id` | Count payment rows and sum recorded amounts once per payment key; never multiply by installments |
| 3 | `fct_olist_orders`: one `order_id` | Retain all statuses, purchase date and source customer keys. LEFT JOIN the unique summaries. Missing child: count=0, amount=NULL, presence flag retained |
| 3 | `fct_olist_order_items`: one `(order_id, order_item_id)` | Retain all statuses, product/seller keys, purchase date, item price and freight. Preserve every Silver item key and amount |
| 4 | `audit_olist_order_reconciliation`: one union `order_id` | Include order, item and payment key sets, even orphans. Keep each side's amounts/presence and `payment − (price + freight)`; difference=NULL if either side is absent |
| 5 | `mart_olist_monthly_category_actuals`: one `(month_start, category_key)` | Delivered items only; GMV, freight, item count and distinct category orders. Reconcile to Silver by status, month and category |
| 6 | `seed_olist_sales_targets`: one `(month_start, category_key)` | After coverage approval, generate the official seed and manifest. Load one target version per build |
| 7 | `mart_olist_monthly_category_performance`: union month/category keys | Aggregate each side first, then FULL OUTER JOIN. Preserve actual-only/target-only rows, coverage, presence and comparison flags |

Suggested implementation paths are `dbt/models/marts/olist/`, the existing Olist intermediate folder, `dbt/seeds/seed_olist_sales_targets.csv`, a new `scripts/generate_olist_targets.py`, and Gold tests under `dbt/tests/`. These paths are proposals, not existing commands or outputs. Keep physical schemas consistent with `profiles.yml`; a marts folder does not create a Gold schema.

For targets, use each baseline category's three-month delivered GMV / 3 ×1.05, rounded half up to BRL 0.01. Covered baseline months without transactions contribute zero. Repeat the same rounded category target across the three evaluation months. New evaluation categories remain untargeted. Include all seed fields and manifest evidence specified in the metric contract; reject missing/negative targets, duplicate keys, invalid periods and evaluation-data leakage.

Use a unique category lookup for the future report, including target-only keys. Do not join the monthly mart to repeated product category keys. Customer/seller dimensions, payment facts, daily/seller marts, repeat/delivery analysis and additional report pages remain deferred.

## Tests to add with the models

| Area | Tests and expected outcome |
| --- | --- |
| Grains and required fields | Non-null/unique dimension, fact, summary and month/category keys; required order/product/purchase-date relationships; valid status/mapping flags; missing prices or invalid required amounts fail |
| Preservation and joins | Compare key sets in both directions with Silver. Multi-item plus split-payment fixtures must not multiply orders, item counts or amounts. Independently reconcile item, freight and payment totals |
| Reconciliation audit | Union key count matches the distinct union from Silver. Test balanced/nonzero differences, missing items/payments/both, zero payments and orphans. A source difference is retained and reported, not forced to zero |
| Categories and dates | Missing/untranslated categories survive; missing-key collisions fail. Multiple products in one category do not duplicate monthly targets. Every target-month day exists; reporting uses purchase month, not delivery month |
| Official generator | Test exact half-up rounding, three covered baseline months including zero-activity cells, identical targets in each evaluation month, version/hash reproducibility and one active version. Changing evaluation actuals must not change targets |
| Generator rejection | Unconfirmed coverage, missing/nonconsecutive periods, malformed inputs, negative/NULL target amounts and duplicate keys fail without publishing an apparent successful seed/manifest |
| Performance | FULL JOIN key union is complete. Covered target-only row: actual=0; uncovered target row: actual/gap/achievement=NULL. Actual-only row: target/gap/achievement=NULL. Zero target: gap calculated when actual known, achievement=NULL |
| Totals and gaps | Headline actual includes untargeted categories, shown separately. Gap/achievement use matched covered rows; any uncovered target makes overall gap/achievement NULL. Recompute achievement from summed amounts, not average percentages |
| Shortfalls and offsets | Compute shortfall per month/category before summing. Verify `Target + signed gaps = matched Actual` and `net gap = positive offsets − shortfall` to the cent. Test zero net gap, both signs and achievement above 100% |

Keep delivered orders without items in the order denominator and expose their count. Do not sum category distinct-order counts to obtain total delivered orders or average category AOVs.

Start the fixture work with existing `o1`: GMV=17, freight=3, payments=19, difference=−1, delivered orders=1 and AOV=17. A raw item/payment join would produce four rows; the Gold joins must retain two items and one order. Add multiple months, missing/zero payments, missing children, canceled orders, missing/untranslated categories, target-only/actual-only rows, uncovered months and zero targets.

Use the independent bridge fixture from the contract: target A=500/B=500, actual A=300/B=600 gives shortfall=200, offset=100 and net gap=−100. With B=700, net gap=0 while shortfall and offset remain 200. Include a category whose positive month offsets a negative month to catch incorrect netting before shortfall aggregation.

## Execution and acceptance

1. **Implement and test the core models first.** Start a Gold implementation branch from the reviewed main and capture its source commit. Add tests with each model; mark M4 In Progress only when implementation starts.
2. **Extend isolated fixtures and CI.** Use a warehouse under `data/ci/`, never the full local warehouse. The current dbt workflow selects `stg_olist_*` and `int_olist_*`: new order summaries would be selected, but marts, seed and most Gold tests need explicit coverage. Extend the selector/tag strategy and assertions with the new models. Keep the Python tests and `stg_sales+` synthetic regression.
3. **Exercise rejection and audit cases deliberately.** Existing Silver relationship tests reject orphan children. Test Gold orphan retention through isolated Gold inputs/unit tests without removing those Silver checks; an invalid source must still block a successful end-to-end build while its audit remains inspectable.
4. **Run the full local Olist build and independent reconciliation.** Compare Silver and Gold key sets, status/month/category totals and every audit side. Preserve the known source differences. Trace sample records and record commands, versions, source hashes, selected periods, counts and failures. Do not treat the historical counts or a fixture PASS as a new full-data result.
5. **Complete targets after the coverage gate.** Run the official generator, seed/build and performance checks on the confirmed window. Reproduce the same targets from the same snapshot/rule/version and independently recalculate sample targets and aggregate bridges.
6. **Accept M4 only with evidence.** All planned relations and required tests must pass; fixture CI and synthetic regression must be green; full-data reconciliation, official coverage/target manifest and execution notes must exist. Any unresolved coverage gate keeps M4 incomplete. Do not prescribe a future PASS count before tests exist.

M5 then adds the single run entry point, checked exports, rerun consistency and publication failure handling. M6 adds the refreshable one-page report, three measured findings and independent BI checks. M4 can supply stable sample data for a report draft; it does not by itself complete M5 or M6.

The readiness finding can be shared with the coverage limitation stated. It is not approval of official report periods, target outputs or a completed Gold layer.
