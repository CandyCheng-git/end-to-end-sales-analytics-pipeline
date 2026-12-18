# Olist analysis: business questions

Draft for M4–M6, 18 December 2026.

This is a portfolio analysis of the public historical Olist dataset, rather than a project commissioned by Olist. The aim is to find useful patterns in sales, customers and delivery performance, and to check that the figures are correct before reporting them.

## Questions to answer

| ID | Question | Measures | Report page |
| --- | --- | --- | --- |
| BQ1 | How did GMV change between comparable months? Was it mainly order volume or basket value? | GMV, eligible orders, AOV, absolute and percentage change, volume/AOV breakdown | Executive Sales Overview |
| BQ2 | Which product categories and sellers contributed most to the change? | GMV share and change, distinct contributing orders, category mapping coverage | Product & Seller Performance |
| BQ3 | How often do customers buy more than once in the selected period? | Delivered orders, active customers, repeat-customer rate | Executive Sales Overview |
| BQ4 | Are late deliveries associated with lower review scores? How does this vary by period or customer state? | Late-delivery rate, delivery and review coverage, order-weighted review score, group sizes | Delivery & Customer Experience |
| BQ5 | Do recorded payments match merchandise prices plus freight? | Item GMV, freight, payment value and discrepancies on matched orders, coverage | Reconciliation detail |

BQ1–BQ4 are the main report questions. BQ5 is a supporting reconciliation analysis; it can sit in the report or in a separate QA summary. Start with [source profiling](olist_profiling.md) and the [data dictionary](olist_data_dictionary.md), then agree on the [metric definitions](metric_definitions.md) before implementing Gold.

## Scope and limitations

- Use purchase dates and comparable calendar periods; show the actual data range and flag incomplete months.
- Amounts are in BRL. GMV is not net revenue, profit, customer lifetime value or platform commission. Olist does not provide reliable cost, refund, tax, discount, margin or marketing spend ledgers.
- Use `customer_unique_id` to identify repeat buyers. The limited historical window cannot establish long-term retention or churn.
- Delivery dates and reviews belong to orders, not individual sellers or items. Keep payments at their own grain too.
- Preserve missing category translations, ZIP matches, dates and child records. Report what is excluded from each measure without dropping the underlying fact rows.
- Comparisons are observational. A relationship between late delivery and review scores does not establish causation. Forecasting, marketing attribution, profitability analysis and production deployment are outside v1.0.
- Keep CSVs, databases, credentials and sensitive records out of Git; check the [dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) licence before sharing derived data or embedded report records.

## Expected output

Three Power BI pages, backed by locally reconciled Gold models and fixture tests in CI. For each main question, record the calculation, model, period, filters and denominator. Save at least three findings with the supporting query/visual, comparison, magnitude, caveat and suggested next step. A finding should be reproducible; an inconclusive result should be labelled as such.

The [milestone plan](portfolio-next-steps.md) specifies the tests and release criteria. The [M3 execution notes](olist-m3-execution-notes.md) contain the existing local Silver results. Gold and the report are not built yet.
