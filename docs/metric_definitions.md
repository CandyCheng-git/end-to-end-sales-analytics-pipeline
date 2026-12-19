# Olist v1.0 metric definitions

These definitions cover the planned Gold models and one-page sales report. See the [model design](olist-m4-design-plan.md) and [delivery plan](portfolio-next-steps.md) for implementation work. The [standalone sensitivity analysis](olist-target-sensitivity.md) applies the target assumptions to a local snapshot; it does not create the official Gold models or target seed.

## Common rules

- Amounts are BRL decimals. Item GMV excludes freight and is not platform revenue, net revenue or profit.
- Facts retain every order status. Reported actuals use `order_status='delivered'`.
- Attribute sales to the source calendar date of `order_purchase_timestamp`. `month_start` is the first day of that month; do not convert purchase timestamps to Sydney time.
- Each source item row counts as one item. There is no independent quantity field; `MAX(order_item_id)` is not an item count.
- Use the original nonblank `product_category_name` as category key. Keep missing categories under a reserved key checked for collisions. Keep untranslated keys and mapping status; English names are labels only.
- Missing values are not zero. A missing required item price is a quality error. A zero denominator returns NULL.

## Metrics

| Metric | Calculation | Notes |
| --- | --- | --- |
| Actual GMV | `SUM(price)` for delivered item rows | Purchase month × category; excludes freight |
| Target GMV | Simulated monthly category target | Same grain as actual |
| Gap | Actual − Target | Negative means below target; NULL when not comparable |
| Achievement % | Actual / Target | Target must be positive; recompute totals from amounts |
| Shortfall | `MAX(Target − Actual, 0)` | Comparable month/category rows only |
| Delivered orders | Distinct `order_id` in the selected period | Calculate totals from the order fact; category distinct counts are not additive |
| Delivered item count | Number of delivered item rows | Additive across months and categories |
| Delivered freight | `SUM(freight_value)` for delivered items | Separate from GMV and targets |
| Delivered AOV | Delivered GMV / delivered orders in the same window | Supporting measure; do not average daily or category AOVs |
| Recorded payments | `SUM(payment_value)`, once per payment key | Report all-status and delivered-order cohorts separately; not dated cash flow |

The report needs four cards: Actual, Target, Gap and Achievement. Other measures support checks and interpretation.

Keep delivered orders without items in the order denominator and report `delivered_orders_without_items`. Do not fabricate payment rows. The source has no refund ledger, payment timestamps or settlement status, so it cannot establish net income. `payment_value` already records the payment amount; do not multiply it by `payment_installments`.

## Simulated targets

Exclude potentially incomplete source boundary months. Use the last three consecutive full calendar months with confirmed source coverage as evaluation months, and the preceding three full months as baseline. If the window is unavailable or coverage is unconfirmed, the official generator must fail rather than choose another rule.

For each baseline category:

```text
monthly_target = ROUND_HALF_UP(sum(three baseline months' delivered GMV) / 3 × 1.05, 2)
```

Count a covered baseline month with no transactions as zero. Use the same rounded category target in each evaluation month. Only baseline data may determine the target.

The 5% uplift is a demonstration assumption, not a forecast or company requirement. A change to the window, uplift or source snapshot creates a new `target_version`. Load one version per mart build so `(month_start, category_key)` stays unique.

The planned seed contains `month_start`, `category_key`, `target_gmv_brl`, `target_version`, `is_simulated=true`, `baseline_start`, inclusive `baseline_end`, `growth_factor=1.05` and `method`. Targets must be non-null and nonnegative; dates must be month starts and category keys nonblank. Its manifest records source SHA256 values, evaluation months, coverage evidence, generator version and command. The official generator, seed and manifest are still planned.

## Coverage, missing targets and totals

Aggregate actual and target separately to month/category grain, then FULL OUTER JOIN. Retain `has_actual_row`, `has_target`, `actual_month_covered` and comparison-eligibility flags.

| Case | Actual | Target | Gap / Achievement |
| --- | --- | --- | --- |
| Both present; target > 0 | Observed amount | Target | Calculate normally |
| Target exists; no transactions; source month confirmed covered | 0 | Target | Gap = −Target; achievement = 0 when target > 0 |
| Target exists; source not loaded or coverage unconfirmed | NULL | Target | NULL; show incomplete data |
| Actual-only or new category | Observed amount | NULL | NULL; show no target |
| Target = 0; actual known | Observed amount | 0 | Gap = Actual; achievement = NULL |

Coverage needs a successful load and an assessment of the source snapshot and selected window. A category with no rows is not evidence that the month is complete. Calendar boundaries also do not establish whether recent orders have reached their final delivery status.

Headline Actual includes all delivered categories. Target sums assigned targets. Gap and Achievement use the same set of targeted, covered rows, with matched Actual shown separately when needed. Also show untargeted category count and GMV. If any target row lacks actual coverage, overall Gap and Achievement are NULL rather than a result based on partial coverage.

When all categories have targets and coverage is complete, Gap equals Headline Actual minus Target. Otherwise label Achievement as applying to targeted categories. Never divide all-category Actual by a partial Target. Recompute total achievement as `SUM(Actual) / SUM(Target)` on the matched set; do not average percentages.

The first report filters whole months and categories only. It has no product, seller or day slicers and does not allocate monthly targets to days.

## Payment reconciliation

Aggregate items and payments independently by `order_id`, then reconcile the union of order and child keys:

```text
expected_total = SUM(price) + SUM(freight_value)
difference = SUM(payment_value) − expected_total
```

Expected total is the source item-plus-freight comparison amount, not verified receivables. If either side is absent, difference is NULL. Report `missing_items`, `missing_payments` and `missing_both`; classify `balanced` or `nonzero_difference` only when both sides exist. Retain child keys missing a parent order as orphans.

Report counts, each side's totals, signed and absolute difference sums, and status breakdowns. Reconcile each side's keys and amounts independently to Silver. Keep source differences instead of forcing them to zero or assuming refunds or discounts.

Do not repeat an order's payment total on each item or allocate it to categories without a separate rule. Likewise, do not copy monthly category targets onto products or items and sum them.

## Gap bridge and shortfalls

Let C contain targeted month/category rows with complete actual coverage:

```text
category_gap = actual_gmv − target_gmv
net_gap = SUM_C(category_gap)
matched_target + net_gap = matched_actual
total_shortfall = SUM_C(MAX(−category_gap, 0))
positive_offset = SUM_C(MAX(category_gap, 0))
net_gap = positive_offset − total_shortfall
```

Reconcile in decimals to BRL 0.01. Calculate shortfall per month/category before adding it across months. Netting a category's months first answers a different question and must be labelled separately. Shortfall measures below-target amounts, not lost revenue or money that can be recovered.

`gap_pct = category_gap / target_gmv` and `achievement_pct = actual_gmv / target_gmv` require a positive target. Achievement can exceed 100%. Signed contribution to net gap is undefined when net gap is zero and can exceed 100% when positive and negative gaps offset. Prefer BRL amounts in the first report.

If any targeted row has unconfirmed actual coverage, do not publish the bridge as complete. Keep actual-only categories outside the comparable bridge and show them separately.

Example fixture, not Olist results: A target=500, actual=300; B target=500, actual=600. Shortfall=200, positive offset=100, net gap=−100, and `1000−200+100=900`. If B actual=700, net gap=0 despite 200 in each direction. Actual=200 and target=100 gives 200% achievement.

There are no budget quantities, prices or mix assumptions. Category contributions locate gaps; they do not establish price-volume-mix causes. Record snapshot as-of evidence, coverage, cohort maturity, seasonality and category-mix limitations in execution notes. Causes and expected improvements need additional evidence.

## Historical baseline and test expectations

The [2026-11-11 preflight](olist-m4-preflight-notes.md) and [baseline JSON](m4-silver-baseline.json) record the full historical Silver snapshot:

| Measure | Historical value |
| --- | ---: |
| Delivered orders / items | 96,478 / 110,197 |
| Delivered GMV / freight | BRL 13,221,498.11 / 2,198,275.64 |
| Delivered-cohort payments | BRL 15,422,461.77 |
| Delivered orders missing payments / with nonzero comparable differences | 1 / 569 |
| Nonzero differences: signed / absolute sum | BRL 2,831.48 / 3,233.00 |

These are full-period values, not three-month report KPIs or Gold acceptance results. Recalculate the selected report period and create a new baseline when source files change.

Existing fixture order `o1` expects GMV=17, freight=3, payments=19, difference=−1 and AOV=17. Gold fixtures must also cover multiple items/payments, months/categories, target-only and actual-only rows, zero targets, missing coverage and totals.

Delivery, repeat/retention, seller, payment-method and review analysis are deferred. Their historical observations do not add requirements to v1.0; define their denominators, dates and filters before restarting that work.
