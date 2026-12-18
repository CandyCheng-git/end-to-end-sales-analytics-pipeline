# Olist migration — detailed portfolio milestone plan

> Updated 18 December 2026. M0–M3 are complete; M4–M9 remain planned. M3 merged in [PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4) on 11 November. Full Olist data was checked locally; CI uses synthetic fixtures.

## Goals, scope and delivery strategy

- **Main dataset:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) — nine related source CSV files containing anonymised historical e-commerce activity. The original synthetic CSV and pipeline remain available for regression testing.
- **Current stack:** Windows + VS Code; Conda (Miniforge) in Docker; Python 3.12, DuckDB, dbt Core / dbt-duckdb, SQL, pytest and GitHub Actions.
- **First release (portfolio v1.0):** M0–M6; reproducible local ingestion, tested dimensional models, documented business metrics, findings and a Power BI report. See [business questions](business_requirements.md) and [metric definitions](metric_definitions.md).
- **Extensions:** M7 marketing acquisition funnel, M8 Databricks / Delta Lake, M9 incremental processing and performance benchmarking. M8 may be prioritised ahead of M7 when cloud-platform evidence is more valuable.
- **Indicative schedule:** 8–12 hours/week; weeks are estimates, not fixed deadlines. Scope and data-quality findings may change effort.
- **Definition of complete:** code and documentation committed, run instructions reproducible, outputs validated, limitations recorded, and the relevant automated or manual checks actually passed.

## Status overview

| Milestone | Outcome | Status | Indicative timing | Depends on |
| --- | --- | --- | --- | --- |
| M0 | Verified local synthetic pipeline preserved | **Completed (baseline)** | 2026-10-25 | — |
| M1 | Olist acquisition, profiling and data dictionary | **Completed (local verification + PR #1 merged)** | 2026-10-25–26 | M0 |
| M2 | Validated Python ingestion into Bronze | **Completed — locally verified** | 2026-11-04 | M1 |
| M3 | dbt Silver source transformations | **Completed — local full-data verification + merged PR #4 + CI** | 2026-11-11 | M2 |
| M4 | Gold dimensional warehouse and reconciled business KPIs | Planned | 2–3 weeks | M3 |
| M5 | Gold quality gates, reconciliation, CI and business variance analysis | **Planned — M3 delivered the initial synthetic dbt fixture CI** | 1–2 weeks | M2–M4 |
| M6 | Power BI dashboard, business insights and portfolio v1.0 | Planned | 2 weeks | M4–M5 |
| M7 | Olist marketing funnel integration | Optional | After v1.0 | M4–M6 |
| M8 | Databricks / Delta Lake implementation | Planned extension | After core validation | M2–M5 |
| M9 | Incremental loads and scalability benchmarks | Optional | Later | M5, ideally M8 |

## Olist flow (Bronze/Silver implemented; Gold and BI planned)

1. Nine Olist CSV sources → Python schema validation, file metadata, ingestion.
2. DuckDB **Bronze** → separate, auditable raw-source tables.
3. dbt **Silver** → typed records, safe deduplication, consistent business keys, documented exceptions.
4. dbt **Gold** → fact and dimension tables plus explicit, reconciled business KPIs.
5. Automated quality checks → CSV/Parquet extracts → **Power BI Desktop**.
6. Later: reproduce and reconcile selected transformations in Databricks / Delta Lake.

Do **not** join order items directly to payments, reviews or raw geolocation and then sum monetary columns. These are potentially one-to-many relationships; aggregate to the intended grain before joining.

---

## M0 — Preserve the verified synthetic pipeline

**Status:** Completed for the baseline pipeline; a release tag or migration branch is *not* yet evidenced by this plan.

**Evidence (local run on 2026-10-25):**
- Docker image successfully built using Miniforge + Conda; Python 3.12.15.
- Ingested 11 synthetic rows into DuckDB.
- dbt Core 1.12.6 / dbt-duckdb 1.11.0: 5 SQL models (1 view + 4 tables), 17 data tests, `PASS=22 WARN=0 ERROR=0`.
- pytest: 11 passed; `data/processed/daily_sales.csv` exported and four daily rows checked.

**Tasks:** Keep `data/raw/sample_sales.csv`, `scripts/ingest_sales.py`, existing dbt models and tests. Before starting M1, ensure the working tree is clean; optionally tag the validated commit as `v0.1.0-synthetic-mvp` and use a feature branch for Olist.

**Acceptance:** Existing Docker Compose flow and Python unit tests still pass after migration changes.

**Suggested future commit (only if new baseline housekeeping changes are made):** `chore: preserve synthetic MVP regression baseline`

## M1 — Olist acquisition and exploratory data profiling

**Status:** **Completed (2026-10-25–26)** · **Depends on:** M0

**Objective:** Establish source semantics and profiling evidence *before* modelling.

**Tasks:**
- Download all nine CSVs from the linked Olist dataset: orders, order items, payments, customers, reviews, products, sellers, geolocation, and category-name translation.
- Keep the downloaded files under `data/raw/olist/` on your machine; extend `.gitignore` and Docker volume configuration as appropriate. Do not commit the raw dataset by default.
- Record provenance, download/revision details, licence terms, schemas, inferred grains, row counts, nulls, distinct keys, duplicate patterns and orphan candidates.
- Investigate `customer_id` versus `customer_unique_id`; `(order_id, order_item_id)` uniqueness; repeated order payments and reviews; duplicate geolocation ZIP prefixes.
- Capture source-quality findings without assuming public reference row counts exactly match the downloaded version.

**Deliverables:** `scripts/profile_olist.py`, `docs/olist_data_dictionary.md`, `docs/olist_profiling.md`, source attribution and reproduction instructions.

**Acceptance criteria:** Every CSV is profiled, key/relationship assumptions are documented, and a reviewer can reproduce reported source counts from the same files.

**Evidence and closeout:** [Merged PR #1](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/1) contains `scripts/profile_olist.py`, source [data dictionary](olist_data_dictionary.md), [profiling report](olist_profiling.md), [executed command record](olist-m1-execution-notes.md), and Git/Docker exclusions for raw CSVs. The supplied local logs verify all nine headers against the dictionary (52 fields), nine CSVs successfully profiled, distinct-key/foreign-key checks, product category and review-grain investigations. After the merge, the local synthetic Docker Compose pipeline loaded 11 rows, built 5 dbt models, passed 17 dbt data tests (`PASS=22 WARN=0 ERROR=0`), and exported `daily_sales.csv`. GitHub Actions passed Python unit tests, but did not independently run the raw Olist profiling or full Docker/dbt pipeline. The original Olist CSVs and generated reports are kept local.

**Following M1, M2 Bronze ingestion was completed locally on 2026-11-04.** Typed models, formal grain validation, category handling and geolocation deduplication belong to M3. Verify licence terms before redistributing any source or derivative data.

## M2 — Python ingestion and Bronze tables

**Status:** Completed (user-supplied local verification on 2026-11-04) · **Depends on:** M1

**Objective:** Load the nine sources into DuckDB without breaking the synthetic pipeline.

**Tasks:**
- Implement `scripts/ingest_olist.py` with checks for missing files, unexpected headers and parse failures.
- Create one raw/typed-as-ingested `bronze.olist_*` table per source. Record ingestion timestamp, filename/checksum and row counts in an audit log or audit table.
- Use deterministic full refresh for v1.0; do not claim incremental ingestion yet.
- Add a dedicated Docker Compose command or service for Olist ingestion; persist generated DuckDB and outputs through host volume mounts.
- Test reruns and failures; make malformed input fail visibly instead of silently dropping records.

**Deliverables:** Ingestion script, Bronze tables, tests, audit evidence, updated run instructions.

**Acceptance criteria:** All nine tables load; counts reconcile to source files; rerunning does not accidentally duplicate records; old synthetic flow remains available.

**Implementation added for review:** `scripts/ingest_olist.py`, fixture-based tests and an `olist-ingestion` Compose service. The loader creates nine all-VARCHAR Bronze tables, checks exact M1 headers, reconciles row counts, stores checksum/ingestion metadata in `bronze.olist_ingestion_audit`, and commits table replacements atomically. Existing `bronze.raw_sales` and the synthetic service remain untouched.

**Commands to verify locally after obtaining all nine ignored CSVs:**
- `docker compose build`
- `docker compose run --rm olist-ingestion`
- Re-run the Olist command to confirm deterministic table row counts.
- `docker compose run --rm pipeline` to check the synthetic baseline.
- `docker compose run --rm pipeline python -m pytest -q` for fixture-based tests.

**M2 acceptance evidence:** [Executed run notes](olist-m2-execution-notes.md) record two successful full-source Docker runs, identical counts for all nine tables (1,550,922 rows total), two audited run IDs with source/Bronze totals matching, 17 local pytest tests and successful post-M2 synthetic dbt/export regression (`PASS=22 WARN=0 ERROR=0`). Results were supplied from Candy's local terminal; the raw Kaggle CSVs were not available to GitHub Actions or this assistant for an independent full-data rerun. Per-file SHA256 values were recorded and rechecked by the loader but were not separately compared with M1 hashes in the shared console output.

**Suggested commit:** `feat(ingestion): load Olist CSV sources into DuckDB bronze`

## M3 — dbt Silver transformations

**Status:** Completed (2026-11-11; [PR #4 merged](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4)) · **Depends on:** M2

**Objective:** Create reliable, explicitly-grained source models.

**Tasks:**
- Create `dbt/models/staging/olist/` and intermediate models as needed; define sources and basic dbt tests.
- Cast dates, timestamps, money, quantities and identifiers; normalise categories where supported by the translation source.
- Validate primary keys / composite keys and document null, duplicate or unmatched records; don't silently suppress exceptions.
- Use `customer_unique_id` for person-level repeat-customer measures; treat `customer_id` as the order-linked customer row.
- Aggregate or deduplicate geolocation at an intentional ZIP-prefix level before joining to avoid row multiplication.

**Deliverables:** Staging/Intermediate SQL models, YAML source definitions and tests, documented Silver model grains and exceptions.

**Acceptance evidence (owner's full local Olist run):** Nine Bronze/Silver sources reconciled at 1,550,922 rows. All nine Olist staging models and two intermediate models built with 56 data tests (`PASS=67 WARN=0 ERROR=0`); ZIP aggregation produced 19,015 unique prefixes and the audited safe order-item join retained all 112,650 order items. The separate synthetic regression returned `PASS=22 WARN=0 ERROR=0`.

**CI evidence:** GitHub Actions now runs 17 Python unit tests plus [synthetic Olist dbt integration](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/blob/main/.github/workflows/dbt-silver.yml) (11 Silver models + 56 dbt tests, category/ZIP/cardinality assertions) and the original synthetic regression (5 models + 17 tests). It uses a **separate ignored `data/ci/sales.duckdb`** for Olist fixture data. CI does **not** download or validate the full Olist CSV snapshot.

**Deliverables / closeout:** [M3 execution notes](olist-m3-execution-notes.md), `dbt/models/staging/olist/`, `dbt/models/intermediate/olist/`, `scripts/ci_olist_fixtures.py`, automated GitHub Actions checks, and [merged PR #4](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/4).

**Accepted limitations:** 610 products missing source category, 13 unmapped category products, ZIP misses on some order-item join rows, and retained delivery/status anomalies. Olist Gold and business revenue definitions are **not** part of M3.

## M4 — Gold star schema and business metrics

Planned · 2–3 weeks (8–12 hours/week) · Requires M3 and agreement on the [business questions](business_requirements.md) and [metric definitions](metric_definitions.md).

The aim is to make sales, payments, repeat purchases and delivery metrics available at the right grain.

### Tasks

- [ ] Review K01–K12: currency, dates, status filters and eligible order sets.
- [ ] Build separate item, order and payment facts and their dimensions, using the `fct_olist_*` and `dim_olist_*` names. Aggregate items, payments and reviews separately before joining to orders. Leave the synthetic marts alone.
- [ ] Add eligibility flags, daily sales mart and reconciliation queries against Silver. Keep facts for excluded orders.
- [ ] Add dbt key, relationship, amount and fanout tests. Extend the fixture CI to cover Gold.
- [ ] Run Gold twice locally on the same source files, record hashes and results in `docs/olist-m4-execution-notes.md`, then review and merge the PR.

### Done when

- The agreed KPI definitions and models cover BQ1–BQ5.
- Required fact and dimension keys are unique and non-null. Mandatory relationships hold; fact counts match Silver, and optional exceptions are counted.
- Item and payment counts and sums are unchanged by joins. Independent Silver queries match Gold counts exactly, money to the cent and rates/averages using the same unrounded inputs. Explain differences in matched payment amounts; no unexplained join inflation.
- Both full-data runs return the same keys, eligible counts and KPI totals, including the period and segment checks in the metric definitions.
- New Gold fixture checks and the existing Silver, synthetic and Python checks pass. Record local results separately from CI and merge the reviewed PR.

Output: dbt SQL/YAML, Gold marts, tests, reconciliation queries and M4 closeout notes.

If installed locally, `validate-data` can help draft reconciliation queries and fixture cases. Check the skill version and verify the tests manually. It has not been run yet.

## M5 — Data quality, CI and business analysis

Planned · 1–2 weeks · Requires M2–M4, including Gold reconciliation.

### Tasks

- [ ] Fill gaps in Python ingestion tests for malformed/missing CSVs, schema validation, rollback, reruns and audit output. Keep the existing M2 tests.
- [ ] Extend Gold fixtures to cover multiple items/payments/reviews/sellers, repeat customers, missing children/dates/categories, invalid amounts, zero denominators and period boundaries. Include an intentionally broken key or inflated join.
- [ ] Extend the [Silver workflow](../.github/workflows/dbt-silver.yml) or add a Gold workflow using the isolated fixture database. Retain [Python tests](../.github/workflows/unit-tests.yml) and the synthetic regression. Document how to rerun failed checks.
- [ ] Rerun the full dataset locally. Record hashes, grain/relationship checks, eligible and excluded counts, matched payment differences and repeated-run totals. Key or reconciliation failures block release; count accepted source exceptions.
- [ ] Compare two complete months using the GMV, order-volume/AOV and category/seller calculations in the metric definitions. Check zero baselines and document repeat-purchase and late-delivery/review patterns with group sizes.
- [ ] Record at least three findings or inconclusive investigations, including the query, period, magnitude, caveat and proposed next step, in `docs/business_insights.md` and `docs/olist-m5-execution-notes.md`.

Use `validate-data` for fixture coverage and reconciliation, and `variance-analysis` after Gold passes its checks. Both are optional local tools, not CI dependencies. Record the version if used and verify calculations against SQL; otherwise do the checks manually. Neither skill has been run for M5.

### Done when

- Gold fixtures and existing regressions pass in CI; a deliberate negative test fails as expected. If merge blocking is needed, configure branch protection separately. CI must not use the original CSVs.
- Full-data rerun still passes M4 checks, with counts and totals reconciled and exceptions explained.
- Order-volume/AOV effects and separate category/seller contributions reconcile to total GMV change within BRL 0.01 at display precision. Explain rounding and label comparisons that are undefined.
- At least three investigations are documented, including any inconclusive results. The analysis is descriptive, not evidence of causation or uplift.
- Local results and CI runs are recorded; the M5 PR is reviewed and merged.

Output: expanded tests/workflow, local QA and recovery notes, analysis queries/results and draft findings.

## M6 — Power BI and portfolio v1.0

Planned · 2 weeks · Requires M4 and M5 to pass.

### Tasks

- [ ] Export Gold facts/dimensions to Power BI Desktop or document a verified connection. Record extraction, version, refresh steps and licence restrictions.
- [ ] Use one-to-many relationships and DAX measures at the intended grain. Recalculate ratios and distinct counts after filtering; don't duplicate order amounts under seller/category filters.
- [ ] Build Executive Sales Overview (BQ1/BQ3, BQ5 reconciliation detail), Product & Seller Performance (BQ2) and Delivery & Customer Experience (BQ4).
- [ ] Check every headline measure against independent Gold queries for the full period, a complete month, category and seller where applicable. Test blank filters, zero denominators and cross-filter behaviour.
- [ ] Publish at least three supported findings in `docs/business_insights.md` with queries/visuals, comparisons, caveats and suggested actions. Save screenshots from the finished report only.
- [ ] Write `docs/olist-m6-execution-notes.md`, update README, and document report regeneration and refresh.

### Done when

- All three pages are available with visible purchase period, BRL, filters, eligible populations, coverage and no-data states. BQ5 is discoverable.
- Counts match the Gold queries exactly; money agrees within BRL 0.01 at display precision; rate/average inputs and display rounding agree. No duplicated sums or unsupported seller attribution.
- At least three distinct, reproducible findings are included. If there aren't enough supported findings, investigate further or agree on a scope change before release.
- A reviewer can reproduce the data and refresh the report. Confirm redistribution terms, review and merge the PR, then release v1.0.

Output: `powerbi/olist_sales_analytics.pbix` (or a versioned Power BI project), shareable screenshots, export/connection instructions, DAX checks and findings.

## M7 — Olist marketing funnel (optional)

**Status:** Optional / not started · **Estimate:** Replan after v1.0 · **Depends on:** M4–M6

**Objective:** Connect sampled seller lead/deal activity with order performance.

**Tasks:** Profile Olist's separate [Marketing Funnel dataset](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist); model marketing-qualified leads and closed deals at their correct grains; link by seller_id with explicit many-to-one handling; segment matched seller cohorts; explain selection and sample limitations.

**Deliverables:** Bronze/Silver marketing sources, seller funnel marts, tests, a documented funnel page or case study.

**Acceptance criteria:** Conversion denominators, joins and population coverage are clearly defined; no claim that the sample represents Olist's full sales funnel.

**Suggested commit:** `feat(marketing): link Olist seller funnel to performance`

## M8 — Databricks and Delta Lake migration

**Status:** Planned extension / not started · **Estimate:** Replan after core validation · **Depends on:** M2–M5

**Objective:** Demonstrate comparable cloud transformations, not simply a notebook screenshot.

**Tasks:** Recreate appropriate Olist Bronze/Silver/Gold processing with Databricks Free Edition, PySpark and Delta where supported; investigate available authentication/external connections and optional `dbt-databricks`; reconcile model counts/keys/metrics with the DuckDB baseline; document compute limitations, elapsed time and costs (if applicable). **Do not assume Free Edition supports every integration.**

**Deliverables:** Runnable notebooks/jobs where available, Databricks architecture, reconciliation evidence, setup guidance without credentials.

**Acceptance criteria:** A reproducible cloud run produces independently checked outputs aligned with local definitions, or platform-related differences are explicitly documented. Do not claim completed integration until verified.

**Suggested commit:** `feat(databricks): reproduce Olist analytics on Delta Lake`

## M9 — Incremental processing and benchmarking (optional)

**Status:** Optional / not started · **Estimate:** Later; replan after M5/M8 · **Depends on:** M5, ideally M8

**Objective:** Investigate repeatable processing under evolving data and higher scale.

**Tasks:** Model historical batch replay with watermarks/checkpoints, idempotent upserts, late-arriving events, retries and observability; compare CSV/Parquet and DuckDB/Databricks execution under documented hardware/compute settings; optionally benchmark a separately licensed, larger public dataset. Distinguish **historical replay simulation** from real streaming.

**Deliverables:** Benchmark methodology, run logs, metrics (time, memory, rows), limitations and any follow-up improvements.

**Acceptance criteria:** Results are repeatable, recorded with test environment and input sizes, and make no unsupported distributed-scale or production streaming claims.

**Suggested commit:** `perf: benchmark incremental replay and query execution`

---

## Next steps

1. Make sure the local branch is clean and up to date with `main`. If Windows/OneDrive Git locks recur, resolve them without losing local changes.
2. Review the [business questions](business_requirements.md) and [metric definitions](metric_definitions.md).
3. Start M4 on a feature branch, then validate the Gold models locally and in fixture CI before moving to M5.

Keep the original 11-row sample working. Update the tracker only when work starts or the listed checks pass. Record full-data results separately from CI, keep raw CSVs, generated databases and credentials out of Git, and check dataset redistribution terms before publishing reports.
