# M4 historical preflight

Checked on 2026-11-11 (Australia/Sydney). This records source and Silver checks before Gold work. It is historical evidence, not a current environment check or a Gold build. The current scope is in the [delivery plan](portfolio-next-steps.md), [Gold design](olist-m4-design-plan.md) and [metric definitions](metric_definitions.md).

## Environment at the time

- [M3 PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) and [documentation PR #5](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/5) had merged. Local and remote `main` were at `cdeac49133516f7299a304fe43acaa14ccc20548`; the working tree was clean.
- All nine CSVs were present. `data/warehouse/sales.duckdb` was 103,034,880 bytes.
- Docker client/server reported 29.4.3; the existing pipeline image ran the read-only checks with Python DuckDB 1.5.6.
- Later checks failed because the `dockerDesktopLinuxEngine` pipe was unavailable. That was the environment state at the end of this preflight. Docker was subsequently restored for the [2026-12-19 sensitivity run](olist-target-sensitivity.md#verified-local-docker-execution).

## Source reconciliation

The historical `m4_preflight.py` script opened DuckDB with `read_only=True`. Docker used `--network none` and read-only input mounts. That script is not included in the repository. The [result JSON](m4-silver-baseline.json) records UTC observation time, around 22:50 Sydney.

- All 9 current CSV SHA256 values and byte sizes matched their latest ingestion audit rows.
- All 9 Bronze and Silver counts matched source/audit counts: 1,550,922 rows in total. These checks used file hashes and audit metadata, not a fresh parse of every CSV row.
- Orders, items, payments, reviews and customers had matching row and distinct-key counts.
- Warehouse SHA256 before and after queries was `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9`.

The run did not rerun ingestion, dbt or pytest, change warehouse contents or upload source files.

| Silver measure | Result |
| --- | ---: |
| Orders | 99,441 |
| Order items | 112,650 |
| Payments | 103,886 |
| Reviews / composite keys | 99,224 / 99,224 |
| Customer records / identities | 99,441 / 96,096 |
| Delivered orders | 96,478 |
| Delivered item rows | 110,197 |
| Delivered item GMV | BRL 13,221,498.11 |
| Delivered freight | BRL 2,198,275.64 |
| Delivered-cohort recorded payments | BRL 15,422,461.77 |
| Delivered AOV | BRL 137.04158575… |
| Delivery-observable / late orders | 96,470 / 6,534 |
| Calendar-date late rate | About 6.7731% |
| Delivered customer identities / repeat identities | 93,358 / 2,801 |
| Full-period repeat-customer rate | About 3.0003% |

Ratios above are displayed at limited precision. Use source amounts and denominators for reconciliation. Delivery and repeat measures are historical observations outside the current v1.0 report scope.

## Exceptions to carry into Gold

| Observation | Treatment |
| --- | --- |
| Delivered orders: 95,908 balanced, 569 with nonzero comparable differences, 1 missing payment | Retain each side's amounts/counts and presence flags; distinguish missing from zero |
| Nonzero differences: signed BRL 2,831.48; absolute BRL 3,233.00 | Keep per-order differences; do not assume refunds or discounts |
| 8 delivered orders missing actual delivery dates; no ordering errors found in the observed eligible set | Retain records; define delivery measures separately if resumed |
| Item join retained 112,650 rows/keys with no missing order, customer, product or seller | Require the new facts and payment-summary joins to preserve grain |
| Customer ZIP misses 302; seller ZIP misses 253 at item grain | Retain through LEFT JOIN; these are not distinct customer/seller counts |
| Products: 32,328 translated, 610 missing category, 13 untranslated | Retain products and mapping status |
| Six historical date roles spanned 2016-09-04 to 2020-04-09 | Keep the observation; v1.0 date dimension covers purchase dates and target months |

The delivered order missing payment is outside the two-sided difference calculation. Subtracting all delivered item-plus-freight amounts from all payments is therefore not the same as summing comparable per-order differences. Full status breakdowns are in the JSON.

## Before Gold implementation

Recheck the source snapshot, warehouse, Docker engine and working tree. Build the dimensions, order summaries, facts, reconciliation audit and monthly category actuals, with fixtures and independent Silver reconciliation. Confirm report coverage and periods before generating official targets. Then complete exports and the one-page report through M5 and M6.

Record source hashes, commit, commands and actual outcomes for the new run. Use a new baseline if the source changes. M4 remains planned until its models and acceptance checks pass; this preflight is not a substitute.
