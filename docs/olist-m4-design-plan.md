# M4 Gold model design

M4 will support monthly category GMV against simulated targets. The question is where a sales manager should investigate below-target results first. Core models, fixed-snapshot targets and performance are implemented and locally verified; PR review remains pending. See the [core execution notes](olist-m4-core-execution-notes.md), [delivery plan](portfolio-next-steps.md) and [metric definitions](metric_definitions.md).

The December 2026 scope replaces the earlier full M4 design. It keeps full refresh and natural business keys, with `_olist_` model names to separate Olist from the synthetic example.

The [2026-12-19 readiness review](olist-m4-readiness.md) checks the merged main inputs and lists model, test and acceptance work. Its original upstream-coverage gate is superseded by the fixed-snapshot contract approved on 2026-12-20.

## Models

All relations below are implemented. The date dimension retains source dates and supports extension through the declared evaluation end; acceptance checks every evaluation-month day.

| Model | Grain and contents |
| --- | --- |
| `dim_olist_date` | One calendar date; purchase-date reporting, including source purchase dates and every day in target months |
| `dim_olist_products` | One `product_id`; original category, English label, mapping status and category key |
| `int_olist_order_items_by_order` | One `order_id`; item count, item-price total and freight total |
| `int_olist_payments_by_order` | One `order_id`; payment count and total |
| `fct_olist_orders` | One `order_id`; all statuses, purchase date, source customer keys, child summaries and missing-data flags |
| `fct_olist_order_items` | One `(order_id, order_item_id)`; all statuses, product/seller keys, purchase date, price and freight |
| `audit_olist_order_reconciliation` | Union of order/item/payment order keys; each side's totals, missing sides, orphans and differences |
| `mart_olist_monthly_category_actuals` | One `(month_start, category_key)`; delivered GMV, freight, item count and distinct orders |
| `seed_olist_sales_targets` | One `(month_start, category_key)`; target, version, baseline and method, loaded by dbt seed |
| `seed_olist_snapshot_months` | One declared month; period role, snapshot/version and availability, with upstream coverage false |
| `mart_olist_performance_totals` | One declared evaluation scope; headline/matched/untargeted amounts, recomputed ratio and comparable bridge subtotals |
| `mart_olist_monthly_category_performance` | Full union of actual/target month/category keys; amounts, gaps, presence and coverage flags |

Power BI needs a category lookup with one row per category key, derived from products and targets as needed. Do not join the monthly category mart to a product dimension on a repeated category key. A separate category warehouse model is not required. Physical schemas follow the repository configuration; the `marts` folder does not imply a schema named Gold.

## Target design

Use the pinned Kaggle artifact `2669146` and the declared February–April 2018 baseline / May–July evaluation. This fixed-snapshot scope was accepted on 2026-12-20. Upstream completeness, extraction cutoff and final order statuses remain unverified; no flag may imply otherwise.

Each baseline category's monthly target is its three-month delivered-GMV total / 3 ×1.05, rounded half up to BRL 0.01. An available snapshot month without category activity contributes zero. Repeat that target across the three evaluation months; new evaluation categories remain untargeted. Label the result **Simulated targets — fixed historical snapshot**.

The generator checks the nine-file lock, successful load and independent baseline amounts, then writes target/month seeds and a reproducible manifest as one bundle. The month seed distinguishes declared snapshot availability from `source_coverage_confirmed=false`. A target-only row has actual=0 only when its snapshot month is available; otherwise actual/gap/achievement are NULL. The performance mart retains actual-only and target-only keys within the declared evaluation scope.

Extend the date dimension through every target-month day. Use one snapshot/target version per build. Empty seeds, duplicate keys, invalid amounts or periods and evaluation-data leakage must fail. Full field definitions and totals are in the metric contract. The standalone sensitivity CLI remains a separate exploratory tool.

## Joins and amounts

- Aggregate items and payments separately to unique `order_id` before joining orders. Do not join raw payments or reviews to items and sum amounts.
- Keep all statuses in facts. Actuals are delivered-only, by source purchase month, with BRL decimal amounts and no Sydney timezone conversion.
- With no child records, count=0 and source amount=NULL. Missing payment and zero payment are different cases. Missing required item price fails quality checks.
- Keep original category keys, missing-category buckets checked for collisions, and untranslated keys with mapping status. English names are labels.
- Keep source customer/seller keys without adding customer/seller dimensions or measures. Only the purchase-date role needs report relationships in v1.0; other source dates may remain as attributes.
- Aggregate actuals and targets separately to month/category, then FULL OUTER JOIN. Never repeat a monthly target on items and sum it.
- The audit covers every order and child key. Compare payment total with item-price plus freight totals. An absent side gives difference=NULL; classify balanced/nonzero only when both sides exist. Flag orphans separately.
- Keep source differences and reconcile independently to Silver. Do not force differences to zero or infer refunds/discounts from them.

## Build order

1. Check the source snapshot and existing environment, preserving uncommitted work. Review the agreed scope before starting a Gold branch.
2. Build date/product dimensions, item/payment summaries, order/item facts and reconciliation audit. Add key, relationship, amount and join-cardinality checks with each model.
3. Build monthly category actuals. Validate the pinned snapshot and declared periods before adding the generator, target/month seeds, manifest and performance mart.
4. Run isolated Gold fixtures, the full local Olist build, independent Silver reconciliation and the synthetic regression. Record commit, source hashes, commands and outcomes.
5. Start the BI draft when amounts and sample exports are stable. Finish M5 exports/reruns and M6 report acceptance before release.

Fixtures must use an isolated warehouse under `data/ci/`, never the full local warehouse. Existing order `o1` expects GMV=17, freight=3, payments=19, difference=−1 and AOV=17. Environment problems can block execution checks; unverified upstream coverage stays a disclosed limitation; invalid or unavailable snapshot inputs block targets. The accepted periods are fixed in the snapshot lock.

## Acceptance checks

| Area | Fail or report |
| --- | --- |
| Keys and relationships | Nonunique fact/dimension/summary/target/mart grains; missing required product, order or purchase-date relationships |
| Join cardinality | Item/payment multiplication or changes to the order/item key sets |
| Source reconciliation | Fact keys/amounts differing from Silver; lost categories or wrong status/month attribution |
| Audit | Lost union keys, missing confused with zero, hidden source differences or discarded orphans |
| Targets | Duplicate keys, negative/NULL amounts, evaluation-data leakage, wrong periods or unreproducible versions |
| Performance | Missing full-join keys, missing targets/coverage treated as zero, division by zero or repeated target sums |
| Regression | Broken synthetic flow, or Silver-only CI described as Gold validation |

Fixtures need multiple items/payments, missing and zero payments, nonzero differences, canceled orders, missing/untranslated categories, multiple products in one category, multiple months, target-only/actual-only rows, zero targets and uncovered months. Calculate expected fixture values independently.

- [x] Models, grains and category/date rules implemented.
- [x] Keys, relationships, join cardinality and independent Silver reconciliation pass.
- [x] Audit preserves source differences, missing sides and orphans.
- [x] Target rule, versions, fixed periods, hashes, snapshot availability and simulated labels are recorded and reproducible; upstream coverage stays unconfirmed.
- [x] Missing/zero targets, coverage and total boundaries pass.
- [x] Gold fixtures and synthetic regression pass; full-data local results are recorded separately.
- [x] [Target execution notes](olist-m4-target-execution-notes.md) record local M4 acceptance; merge review is pending.

## Gap analysis and release review

Use one covered, targeted comparison set. Show signed category gaps, shortfalls and positive offsets. `Target + SUM(signed gaps) = matched Actual` must reconcile to the cent. If the chart groups smaller categories into Other, keep both signs and reconcile that group too. Shortfall totals are not net gap.

Rank BRL shortfalls first, using percentages for context; a large percentage on a small base is not automatically a high priority. Do not divide by zero net gap. Budget quantities, prices and mix are absent, so category contributions cannot establish price-volume-mix causes.

Each finding needs period, category, Actual/Target, gap, offsets, limitations and a next investigation. Mark unsupported causes as unconfirmed. A waterfall or ranking plus bridge can fit on the one planned page.

Before release, check:

- Same periods, categories, status, snapshot, target version and coverage across calculations; untargeted and uncovered rows shown.
- Signed gaps, negative shortfalls and positive offsets reconcile.
- Actuals, targets, exports and BI checked by at least two independent calculations; sample records traced from source item through Silver, Gold, export and BI.
- Achievement above 100%, zero targets/net gap, empty selections and missing targets/coverage handled.
- Selection fixed before reviewing outcomes; seasonality, category mix, source truncation and recent delivered-cohort maturity explained.
- Charts show BRL, whole months, comparison set and Simulated targets. Conclusions distinguish observed gaps from causes and GMV from revenue/profit.
- `docs/analysis_validation.md` records queries/runs, samples, differences, open questions and the sharing assessment. Record checks as passed only after execution.

## Historical preparation checks

On 2026-12-09, local and GitHub `main` were at `cdeac49133516f7299a304fe43acaa14ccc20548`. All nine CSV hashes matched the [2026-11-11 baseline](m4-silver-baseline.json). The warehouse was 103,034,880 bytes, with SHA256 `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9`.

Docker's Linux engine was unavailable then. That check covered Git, file hashes and the original orders CSV; it did not query Silver, ingest data, build models, seed or run tests. Docker was later restored and used for the sensitivity run on 2026-12-19.

The December 9 order-count review found these candidate periods:

| Purchase month | All-status orders | Delivered orders | Assessment at the time |
| --- | ---: | ---: | --- |
| 2018-03 | 7,211 | 7,003 | Baseline candidate |
| 2018-04 | 6,939 | 6,798 | Baseline candidate |
| 2018-05 | 6,873 | 6,749 | Baseline candidate |
| 2018-06 | 6,167 | 6,099 | Evaluation candidate |
| 2018-07 | 6,292 | 6,159 | Evaluation candidate |
| 2018-08 | 6,512 | 6,351 | Check tail truncation and unfinished orders |
| 2018-09 | 16 | 0 | Sparse tail; not selected |
| 2018-10 | 4 | 0 | Sparse tail; not selected |

The last August purchase was `2018-08-31 16:13:44`. Month-boundary records, matching hashes and successful ingestion did not certify upstream completeness. No official report periods were locked by that check. The later sensitivity study used February–April as baseline and May–July for evaluation, with explicit snapshot limitations.

## Deferred models and measures

Payment fact, customer/seller dimensions, daily/seller marts, review summary, repeat/delivery measures, other date roles and the three-page BI design remain deferred. Marketing, Databricks, incremental processing and benchmarks are outside v1.0. Keep the completed Bronze/Silver models and historical baseline.
