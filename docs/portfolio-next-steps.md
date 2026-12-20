# Sales analytics delivery plan

The v1.0 report will help a sales manager compare monthly delivered item GMV with simulated category targets and decide where to investigate first. It will use one Power BI page, three findings and a short demo. The agreed scope dates from 2026-12-09.

M0–M3 are complete. M4 covers core Gold, fixed-snapshot simulated targets and performance; [execution evidence](olist-m4-target-execution-notes.md) records the results. M5 adds the [single run entry point and checked exports](olist-m5-execution-notes.md). Upstream coverage remains unconfirmed. M6 remains planned. The separate [target-sensitivity CLI](olist-target-sensitivity.md) compares 0%, 5% and 10% assumptions.

## Milestones

| Milestone | Work | Acceptance |
| --- | --- | --- |
| M0–M3 | Synthetic baseline, profiling, Bronze, Silver and fixture CI | Complete; see the historical evidence below |
| M4 | Core Gold plus fixed-snapshot simulated targets/performance | Verified: pinned inputs, reproducible targets, snapshot availability tests and independent full-data reconciliation |
| M5 | Repeatable run, checked exports and quality gates | Verified: identical rerun exports; failed inputs/tests keep the previous release |
| M6 | One Power BI page, three findings and three-minute demo | Refreshable report, verified measures and completed M4/M5 checks |
| M7 | Marketing funnel | Deferred; reassess after v1.0 |
| M8 | Databricks / Delta Lake | Deferred; reassess after v1.0 |
| M9 | Incremental processing and benchmarks | Deferred; reassess after v1.0 |

This file tracks delivery scope and status. The [Gold design](olist-m4-design-plan.md) defines models; [metric definitions](metric_definitions.md) define calculations. Earlier Week 4–12 estimates are no longer the schedule. Set dates from available effort and completed work.

## M4: Gold and target gaps

Build two facts, date/product dimensions, required order summaries and reconciliation audit, monthly category actuals, simulated targets and the performance mart. Keep payments as a separate order summary rather than a payment fact for this release.

Actuals are delivered-only item GMV in BRL, excluding freight, by purchase month and category. Targets use the declared February–April 2018 snapshot average ×1.05 for each May–July evaluation month. Record the rule, periods, version and source hashes. The uplift is a demonstration assumption.

Check keys, relationships, join cardinality, source amounts, category coverage and missing/zero targets as models are built. Reconcile signed gaps, shortfalls and positive offsets on one comparison set: `Target + signed gaps = matched Actual`. GMV targets alone cannot support price-volume-mix attribution.

Gold fixtures belong in an isolated warehouse under `data/ci/`. Record full-data local runs separately from fixture CI, using actual commands and outcomes rather than predicted PASS counts.

## M5: Reruns and exports

`scripts/run_olist.py` rebuilds the snapshot and publishes a checked export set. The [run guide](olist-m5-execution-notes.md) records the commands, CSV formats, recovery steps and test results. Acceptance covers:

1. Provide one entry point for Olist ingestion → dbt seed/build → checks → export. Stop on the first failure and return nonzero. Keep the synthetic regression available.
2. Export performance, date/category lookups and a quality summary with fixed columns, dates, decimal precision and NULL representation.
3. Record snapshot, target version and run in an export manifest. Publish a complete set only after checks pass; never mix old and new files into an apparent success.
4. Test rerun consistency, malformed/missing input, export keys/totals, selected-period boundaries, missing coverage, zero net gap, offsets and achievement above 100%.
5. Trace selected items from source through Silver, Gold and export. Use an independent calculation, not a second invocation of the same query.
6. Document setup, execution, failure recovery, coverage limitations and the export handoff for a future BI refresh.

M4 checks individual models. M5 checks the run across steps; it does not require a new orchestration platform.

## M6: Report and demo

A draft report can start when M4 measures and sample exports are stable, alongside M5. Release waits for both milestones to pass.

The page needs Actual, Target, Gap and Achievement cards, monthly actual/target trends, category shortfall ranking and detail. Use a category-gap chart or waterfall with a reconciled bridge. Filters cover whole months and categories only. Show the source period, BRL, delivered-only purchase-month basis and the label **Simulated targets**. Include matched Actual, untargeted categories, coverage and classification/payment-reconciliation limitations where relevant.

Deliver:

- A working `.pbix` or Power BI project that refreshes, with screenshots from that report.
- `docs/business_insights.md`: three measured findings with period, category, values, denominators, supporting query/chart, next investigation and limitations. Use inconclusive where evidence is insufficient.
- `docs/analysis_validation.md`: methods, independent checks, source/run references, spot checks, open issues and a Ready to share / Share with caveats / Needs revision assessment.
- README instructions for setup and refresh, plus a three-minute demo covering the user question, data flow, checks and findings. A live demo with a script is sufficient; video is optional.

Check report totals and slicers against independent SQL. Include empty selections, zero/missing targets, achievement above 100%, and missing coverage. Source coverage, order maturity, seasonality and category mix need review before sharing. Observed gaps do not establish causes or prove an improvement in sales.

Public deployment, sign-in and Power BI Service publication are not required.

## Deferred work

| Area | Deferred |
| --- | --- |
| Gold | Payment fact, customer/seller dimensions, daily/seller marts, review summary |
| Measures | Repeat/retention, delivery, seller/payment-method analysis and other date roles |
| BI | Separate Product/Seller and Delivery/Customer Experience pages |
| Platform | Marketing, Databricks/Delta, incremental processing, streaming and benchmarks |

Keep the existing Bronze/Silver models and regression baseline. Restart deferred work with its own metric definitions and acceptance criteria.

## Next work

The [M4 readiness review and checklist](olist-m4-readiness.md) records the checks against merged main and the next models, tests and acceptance gates.

The [coverage review](olist-m4-coverage-review.md) preserves the missing upstream evidence and verified version-2 file binding. On 2026-12-20 the user accepted a fixed historical snapshot for M4. The revised [metric contract](metric_definitions.md) pins February–April / May–July 2018 and labels all targets as simulated; it does not certify upstream completeness or final order statuses.

The generator, target/month seeds, date extension, performance tests, independent full-data reconciliation and repeatability checks have M4 evidence. M5 adds isolated full-run warehouses, checked performance/lookups/quality exports and an atomic publication pointer. M6 has not started.

## Completed milestones

| Milestone | Date and evidence |
| --- | --- |
| M0 | Local run on 2026-10-25: Docker/Miniforge Python 3.12.15, 11 synthetic input rows, dbt Core 1.12.6 / dbt-duckdb 1.11.0, 5 models + 17 tests (`PASS=22 WARN=0 ERROR=0`), 11 pytest tests and four checked daily export rows. No release tag was recorded in this plan. |
| M1 | Profiling on 2026-10-25–26 and merged [PR #1](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/1): nine CSVs, 52 source columns checked in order, keys/nulls/relationships investigated. Synthetic regression passed after merge. See [execution notes](olist-m1-execution-notes.md), [dictionary](olist_data_dictionary.md) and [profiling results](olist_profiling.md). |
| M2 | Local verification on 2026-11-04: two full refreshes, each 9 tables and 1,550,922 rows; both audit totals matched. Atomic replacement retained audit history; reruns did not accumulate source rows. 17 pytest tests and synthetic `PASS=22` regression passed. See [execution notes](olist-m2-execution-notes.md). |
| M3 | Local verification and merged [PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) on 2026-11-11: nine staging models, two intermediate models, 56 dbt tests (`PASS=67`); 1,550,922 Bronze/Silver rows reconciled, 19,015 unique ZIP prefixes and 112,650 item keys retained after the audited join. Synthetic regression returned `PASS=22`. See [execution notes](olist-m3-execution-notes.md). |

Historical M1 CI ran Python tests only. M3 added isolated Olist fixture dbt CI and the synthetic regression. Current sensitivity tests are also synthetic; see the [analysis guide](olist-target-sensitivity.md). Full original Olist execution remains local.

M3 retained 610 products missing categories, 13 with untranslated categories, item-grain ZIP misses and delivery/status anomalies. These remain explicit cases for Gold definitions rather than reasons to drop records.

Keep raw CSVs, generated warehouses and credentials out of Git. Retain Olist attribution and check redistribution terms before publishing data or charts. Describe implemented and verified work separately from plans.
