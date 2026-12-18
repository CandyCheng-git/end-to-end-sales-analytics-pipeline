# Olist business requirements — proposed portfolio v1.0

**Status:** Draft for M4–M6 review (2026-12-18). These are analyst-proposed requirements for a historical public dataset, not requirements provided by Olist or evidence of a client engagement. No Gold metrics or reports have been built or validated yet.

## Business objective

Help a hypothetical marketplace decision-maker understand sales movement, product/seller contribution, customer purchasing behaviour and delivery experience using traceable, reconciled data. The outcome is a reproducible analytical case study, not a forecast or a claim of revenue uplift.

**Data:** Nine local CSVs from the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), ingested and transformed through M3. See the [source dictionary](olist_data_dictionary.md), [source profiling](olist_profiling.md) and [Silver evidence](olist-m3-execution-notes.md). Dates, currency and eligibility are governed by the [draft metric contract](metric_definitions.md).

## Priority questions and decisions

| ID / priority | Proposed business question | Decision supported | Required measures and cuts | Deliverable |
| --- | --- | --- | --- | --- |
| BQ1 / Must | How did observed delivered-item GMV change between comparable months, and is the change associated with order volume or basket value? | Choose where to investigate changes in sales performance | GMV, GMV-eligible orders, AOV, absolute/percentage change, volume/AOV bridge; purchase month | Executive Sales Overview |
| BQ2 / Must | Which product categories and sellers account for the change or concentration in GMV? | Prioritise category and seller investigation | GMV, GMV share, distinct contributing orders, category mapping coverage; category, seller, purchase month | Product & Seller Performance |
| BQ3 / Must | How often do observed customers purchase again in the selected window? | Identify segments for further customer-retention investigation | Delivered orders, active customers, repeat-customer rate; customer identity, purchase month/window | Executive Sales Overview |
| BQ4 / Must | How do delivery timeliness and available review scores vary by order period and customer region? | Prioritise delivery-quality investigation | Late-delivery rate, delivery-date coverage, reviewed-order coverage, order-weighted review score; late/on-time, customer state | Delivery & Customer Experience |
| BQ5 / Should | How do recorded payment and freight amounts compare to item GMV on a matched order population? | Identify reconciliation exceptions rather than assume revenue | Payment value, freight, item GMV, signed discrepancy and coverage | Executive QA detail or supporting reconciliation report |

These report pages are **planned**; M4 must first approve the definitions, build the Gold facts/dimensions and validate the data; M5 must certify quality and analyse changes; M6 delivers the report. See the [task tracker](portfolio-next-steps.md).

## Scope and constraints

- Use purchase-date attribution for the primary analysis and only compare fully covered calendar periods, with source date bounds disclosed. Statuses reflect the historical extract, not real-time state.
- Track monetary amounts in BRL. Item GMV is not merchant revenue, net revenue, profit, customer lifetime value or platform commission. The source does not contain reliable cost, refund, tax, discount, margin or marketing spend ledgers.
- Derive customer identity from `customer_unique_id`, not order-linked `customer_id`. A repeat rate within a window is not long-run retention or churn. The left/right edges of the historical extract censor customer history.
- Use order-level delivery and review metrics; an order can have multiple items, sellers, payments or reviews. Do not assign a whole order's payment, review score or delivery outcome to individual sellers without an explicit attribution method.
- Keep untranslated categories, unavailable ZIP matches, missing delivery dates and uncovered payments/items visible in quality counts. Exclusion from a metric is not deletion from the analytical facts.
- The source is historical and observational. Associations between delivery and reviews or between category shares and sales do not establish causation; proposed interventions should be tested separately. No live marketing attribution, profitability, forecasting, causal uplift or incremental production deployment in v1.0.
- Do not publish raw CSVs, warehouses, credentials or sensitive records. Confirm current dataset licence/redistribution terms before releasing derived data, charts or a report with embedded records.

## Acceptance and decision-ready evidence

1. Each Must question maps to the approved metric contract, a Gold model/grain and a report visual; BQ5 has a reproducible matched-population reconciliation even if it is not a main dashboard visual.
2. Each headline KPI specifies the period, unit, population, filters, denominator (where applicable), exclusions and whether the period is complete.
3. Validate full-data outputs locally and a deterministic synthetic fixture in CI independently. Require zero unexplained key duplication or join inflation and reconcile money at cent precision against source-grain queries.
4. Produce at least three distinct, reproducible observations across the questions using validated data, each with a metric, comparator, period, supporting query/visual, magnitude, caveat and a proposed next action. Do not invent an insight or claim measured uplift.
5. Deliver three Power BI pages with documented refresh steps and independently reconciled headline values. Until then, requirements and all proposed KPIs are not implemented.

## Evidence and limitations

M3 already documented 1,550,922 Bronze/Silver observations, preserved separate child grains and recorded missing categories and delivery/ZIP exceptions. The full original CSVs are only available locally; GitHub CI uses a small synthetic fixture. No observed Olist Gold totals, growth drivers, correlation, dashboard screenshot or business outcome is claimed here.
