# Olist metric definitions

Draft, 18 December 2026. Agree on these definitions before writing the Gold SQL. See the [business questions](business_requirements.md) for context. No KPI values have been calculated yet.

## Calculation rules

- **Dates:** Use the date of `order_purchase_timestamp` for all primary measures. Keep source timestamps as recorded (no timezone conversion). Use [start, end) periods; record min/max dates and flag or exclude partial months before comparison.
- **Currency:** BRL. Preserve fixed-point precision from Silver's `DECIMAL(18,2)` prices, freight and payments; round ratios only for display. Reconcile money to the cent. These measures cannot establish net revenue, profit, commission, taxes, refunds or discounts.
- **Status:** Use `order_status = 'delivered'` for the main measures. Keep all statuses in facts; flag anomalies rather than overriding the source status.
- **Missing data:** Retain rows and count missing or invalid amounts, children, identities, dates and lookup matches. Return NULL for undefined or unsupported measures; distinguish zero eligible rows from an actual zero amount. Do not treat missing money or reviews as zero.
- **Filters:** Whole-order measures use purchase date, order attributes, order-linked geography or customer identity. Category/seller filters apply only to item measures and distinct contributing orders unless an allocation rule is separately agreed. Recompute ratios and distinct counts at the selected grain; do not sum across dates or categories.

### Eligible orders

All sets below are at order grain. Use flags or separate queries, not row deletion.

| Set | Grain | Criteria |
| --- | --- | --- |
| D — delivered orders | order_id | Delivered status and valid non-null purchase date within the requested period, including orders without items/payments/reviews |
| G — GMV-eligible orders | order_id | D with at least one item, and every item has a non-null, non-negative price; exclude the whole order from G if any item price is invalid, and count/explain that exclusion |
| F — freight-eligible orders | order_id | G where every item has non-null, non-negative freight |
| P — payment-eligible orders | order_id | D with at least one payment and all payment values non-null and non-negative |
| C — comparable payment orders | order_id | Intersection of F and P; compare only these matched orders |
| U — identity-eligible orders | order_id | D with a valid order-linked customer and non-null customer_unique_id |
| L — delivery-date-eligible orders | order_id | D with actual and estimated customer delivery dates present and both calendar dates at or after purchase date |
| R — reviewed orders | order_id | D with at least one valid review score (integer 1–5) at the preserved review-pair grain |

Count D and each subset. Report exclusion reasons, including delivered orders with missing purchase dates. Flags can overlap, so do not add their counts. Investigate unusual payment types rather than automatically excluding them.

## KPIs

| ID / metric | Formula | Source and grain | Eligibility / validation |
| --- | --- | --- | --- |
| K01 Delivered-item GMV (BRL) | SUM(item.price), excluding freight | `stg_olist_order_items` at (order_id, order_item_id), joined to orders | Items belonging to G, filtered by purchase date, category/seller where relevant. Recompute from keyed Silver items; unchanged count and sum after dimension joins. |
| K02 Delivered orders | COUNT(DISTINCT order_id) | `stg_olist_orders`, order grain | D, independent of item/payment/review coverage; reconcile to status/date-qualified orders. |
| K03 GMV-eligible orders | COUNT(DISTINCT order_id) | Orders in G | Whole order count for AOV; category/seller contributing-order count only within the item slice; show G/D coverage at whole-order scope only. |
| K04 AOV (BRL/order) | K01 / K03, on identical whole-order scope | G, order grain (aggregate items once per order) | NULL if no eligible orders. Validate against AVG(per-order GMV) and do not present as all-delivered-order AOV. |
| K05 Freight (BRL) | SUM(item.freight_value) | Item grain, aggregated to order when needed | F; disclose F/G coverage; reconcile directly from scoped Silver items. |
| K06 Recorded payment value (BRL) | SUM(payment_value) | `stg_olist_order_payments` at (order_id, payment_sequential) | P; payment date unavailable, so use order purchase date; report P/D coverage. Sum each payment record once, do not multiply by installments. Reconcile against payment-grain Silver. |
| K07 Matched payment difference (BRL) | Per-order SUM(payment_value) − (SUM(price) + SUM(freight_value)); also SUM of differences across C | Pre-aggregated items and payments, each one row/order | C only; record C/D coverage, per-order mismatch count (difference ≠ BRL 0.00), SUM(signed difference) and SUM(ABS(per-order difference)). Zero unexplained *join* inflation required; non-zero source differences are investigated, not forced to zero or called refunds. |
| K08 Active customers | COUNT(DISTINCT customer_unique_id) | `stg_olist_customers` joined via orders.customer_id | U; distinct in whole window. Validate against grouped identity-level delivered order counts. |
| K09 Repeat customer rate (%) | 100 × COUNT(identities with at least 2 distinct U orders in window) / K08 | Identity-level aggregation, order grain before grouping | U; NULL for no active customers; not cohort retention or churn. Compare equivalent observation windows and disclose censoring. |
| K10 Late delivery rate (%) | 100 × COUNT(L orders with actual delivery date > estimated delivery date) / COUNT(L) | `stg_olist_orders`, one row/order | L; calendar-date comparison (same day is on time); exclude/flag missing or implausible dates; disclose L/D coverage. |
| K11 Review coverage (%) | 100 × COUNT(R) / COUNT(D) | `stg_olist_order_reviews`, aggregated to order | D (including unreviewed orders), NULL if none. Reconcile counts to distinct valid reviewed order IDs. |
| K12 Order-weighted review score (1–5) | AVG(order_review_mean), where order_review_mean = AVG(valid review scores on that order) | Preserved (review_id, order_id) records, then order grain | R; each reviewed order receives one weight, regardless of number of reviews; invalid scores counted, never imputed. Compare late/on-time only on L ∩ R and report group sizes/coverage. |

M3 found eight delivered orders without actual delivery dates and six canceled orders with actual delivery dates. See [M3 notes](olist-m3-execution-notes.md). These are source exceptions, not late-delivery results or evidence of seller responsibility.

## Monthly comparison (M5)

- **Period variance:** K01(current) − K01(base). Relative variance = 100 × absolute variance / K01(base); NULL if base is zero or absent. Use two comparable purchase periods and identical filter semantics and eligibility.
- **Volume/AOV bridge:** with full-precision AOV A and GMV-eligible order count N, calculate volume effect = (N1 − N0) × A0 and basket effect = N1 × (A1 − A0). Their sum equals GMV1 − GMV0 algebraically when both AOVs exist. The basket effect includes the interaction. This is a decomposition, not a causal estimate. Reconcile at display precision (BRL 0.01), retain exact arithmetic or separately explain rounding; do not fill missing AOV when a period has zero eligible orders.
- **Category/seller contribution:** change in K01 per category or seller across the same periods; include categories with no eligible items in one period as zero contribution if the period is fully covered. Sum the mutually exclusive contributions to total GMV variance. GMV share = 100 × segment K01 / overall K01 in the same date/order scope; NULL when denominator is zero. Do not add category and seller breakdowns together. Use original category IDs/names plus mapping status; show missing and untranslated buckets, not invented translations.
- Compare late/on-time review score using L ∩ R; show group sizes and reviewed-order coverage separately for each group. Avoid causal language or small-sample rankings. If sample size/coverage is too limited, flag the observation rather than make a recommendation.

## Proposed Gold grain and relationships

Planned names use the Olist prefix to avoid collisions with the synthetic marts.

| Model | Unique grain | Purpose / join |
| --- | --- | --- |
| `fct_olist_order_items` | (order_id, order_item_id) | All item rows; join order attributes and stable keys for date, customer, product, seller; money is item-level. |
| `fct_olist_orders` | order_id | All orders; purchase date, status, order-linked geography, customer identity, child-coverage and eligible-population flags; item/payment/review summaries from separate order-grain aggregates. |
| `fct_olist_order_payments` | (order_id, payment_sequential) | All payment records, linked to order/date/customer keys; no payment-to-item allocation. |
| `int_olist_order_item_summary` | order_id | Count items; sum price/freight separately with invalid-amount flags before joining orders. |
| `int_olist_order_payment_summary` | order_id | Count payment rows and aggregate value/validity before joining orders. |
| `int_olist_order_review_summary` | order_id | Count reviews, valid scores and per-order mean from preserved review pairs. |
| `dim_olist_customers` | customer_unique_id | One stable identity row; order-linked customer_id and region stay on order fact, no arbitrary latest address or SCD assertion. |
| `dim_olist_products` | product_id | Use enriched Silver products, retaining Portuguese category, translation and mapping status. |
| `dim_olist_sellers` | seller_id | Seller attributes/region; optional ZIP lookup at existing unique ZIP grain. |
| `dim_olist_date` | calendar_date | Continuous purchase-date calendar with year/month; explicit date role for secondary metrics if added. |
| `mart_olist_daily_sales` | purchase_date | Additive sums and order-grain counts; AOV recalculated from sums/counts, distinct customers not summed across dates. |

Use one-to-many dimension-to-fact relationships, single-direction filtering in BI; keep facts separate. Use order attributes or one-row/order summaries when enriching items/payments, never raw child-to-child joins. Do not copy order-level amounts into item-grain facts or sum them there.

## Checks before using the metrics

- Check required keys for nulls and duplicates, validate mandatory relationships, and match fact counts to Silver. LEFT JOIN optional children. Enrichments must preserve item/payment counts and decimal totals; record new exceptions.
- Recalculate all eligible sets and KPIs directly from Silver. Compare the full snapshot, at least one complete month, and a category and seller for item metrics. Counts must match exactly; money must match to the cent before rounding. Compare the unrounded numerator and denominator of rates/averages, then check display rounding and zero denominators.
- Test fixtures covering multiple items/payments/reviews/sellers, repeat buyers, missing children, unknown category/ZIP, invalid amounts, missing or inconsistent delivery dates, empty denominators and date boundaries. Add a deliberate fanout or failing assertion; confirm the check fails. Verify expected exclusions.
- Run Gold twice locally on the same nine files and record their ingestion hashes. Save queries, test logs, eligible/excluded counts and totals in the M4/M5 notes. CI uses synthetic fixtures only.
- Compare the Power BI DAX results with the same Gold reference queries for the whole window, a month, category and seller where applicable.

See the [milestone plan](portfolio-next-steps.md) for release checks.
