# M4 fixed-snapshot targets and performance

Implemented on 2026-12-20 on `codex/m4-snapshot-targets`, from verified `main@8b60265a870ae57a4996c2164c5d7981f55bcfbc`. The user accepted a fixed historical snapshot with simulated targets before implementation. The English [metric contract](metric_definitions.md) and [acceptance design](olist-m4-design-plan.md) were revised first.

## Scope and limits

The nine-file lock in `config/olist_fixed_snapshot.json` identifies Kaggle version 2 / artifact `2669146`. Baseline is February–April 2018; evaluation is May–July. These are declared demonstration periods, not certified complete months. The [coverage review](olist-m4-coverage-review.md) still lacks upstream monthly completeness, extraction/status cutoffs and eventual delivery outcomes. Every output retains `source_coverage_confirmed=false` and the label **Simulated targets — fixed historical snapshot**.

Targets use delivered baseline item GMV / 3 ×1.05, rounded half up to BRL 0.01, repeated in each evaluation month. The generator uses integer cents; the independent checker uses Decimal arithmetic. Evaluation amounts do not set targets. The 5% uplift is an assumption, not a forecast or company budget.

## Implementation

- `generate_olist_targets.py` verifies all nine hashes, headers, sizes and row counts, the latest complete load audit, exact Bronze contents, Silver counts and independent baseline amounts. Sources and warehouse are opened read-only. Invalid inputs publish no bundle; an existing output directory is refused.
- A bundle contains target and month CSVs plus `manifest.json`: snapshot lock, version, command, generator hash, output hashes and limitations. Versions and seed bytes are deterministic; the manifest's run time and command can differ.
- `seed_olist_snapshot_months` declares three baseline and three evaluation months. Availability describes validated inputs to this fixed comparison; it does not certify upstream coverage. Repository seed files contain headers only and fail target acceptance when empty.
- `mart_olist_monthly_category_performance` retains the evaluation actual/target key union. Target-only rows have actual=0 only for available snapshot months. Unknown actuals, missing targets and zero targets keep their distinct NULL/zero semantics. Observed amounts remain visible separately.
- `mart_olist_performance_totals` separates headline, matched and untargeted actuals. It recomputes achievement from matched sums, retains comparable shortfall/offset subtotals and makes overall Gap/Achievement NULL if a target is unavailable. Filter performance rows before recalculating report totals; do not reuse this all-scope row for a filtered selection.
- `dim_olist_date` accepts `olist_date_end`; target tests check every evaluation-month day. Fixtures extend through June even though source activity ends in May.

Runtime seed paths must be relative to `dbt/`. A local build exposed dbt overwriting CSVs when given an absolute seed path; the path guard now rejects that case before execution, and a rejection check verifies the CSV bytes stay unchanged. Those failed generated bundles were discarded from acceptance; original CSVs and the original warehouse were unchanged.

## Local checks

Runtime: existing Docker image, Python 3.12.16, DuckDB 1.5.6, dbt Core 1.12.8 / dbt-duckdb 1.12.0. No original data was downloaded by CI. The workflow uses its separately pinned dbt versions and synthetic inputs.

| Check | Observed result |
| --- | --- |
| Python suite | 65 passed |
| Existing Silver/core fixture phases | `PASS=81` / `PASS=143`; independent tuple checks and all eight core rejection cases passed |
| Extended target fixture build | `PASS=155 WARN=0 ERROR=0`: 21 models, 2 seeds, 121 data tests, 10 unit tests and 1 path-guard hook |
| Fixture independent comparison | 9 target cells, 10 performance cells; headline Actual 28.00, Target 28.56, matched Actual 20.00, untargeted 8.00, Gap −8.56 |
| Target rejection | Empty/negative targets, mixed version, unsupported upstream claim, unavailable month and wrong target amount fail dbt data tests; the seed tables are restored afterward |
| Absolute-path rejection | Command rejected; generated CSV bytes preserved |
| Synthetic regression | Five models, 17 data tests, one path-guard hook: `PASS=23 WARN=0 ERROR=0`; daily CSV export succeeded |
| Full original snapshot, isolated copy | Same M4 selection: `PASS=155 WARN=0 ERROR=0`; independent raw CSV/Gold reconciliation passed |

Unit cases cover empty selections, missing/zero targets, unavailable snapshot months, >100% achievement, new categories, zero net gap with nonzero offsets and date extension. Python cases cover exact half-up cents, missing baseline activity, source/load/Silver drift, malformed keys/dates/amounts, evaluation isolation, output integrity, repeatability, unsafe output paths and failed-write cleanup. The fixture workflow retains the original Silver and synthetic checks.

The merge review added zero-target aggregate checks. The independent checker now requires NULL achievement when total Target is zero, consistent with Gold and the metric contract. The updated suite and full-snapshot reconciliation passed; amounts and target version were unchanged.

## Full-data results

The original `data/warehouse/sales.duckdb` was copied to `data/ci/m4-snapshot-full/sales.duckdb`. Gold writes went only to that copy. The original warehouse SHA256 before/after remained `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9`.

The checker reconciled all 1,273 observed all-period month/category actual cells directly to the original CSVs, all 216 target cells and the 218 evaluation performance keys. Amounts below describe this fixed snapshot only:

| May–July 2018 measure | BRL |
| --- | ---: |
| Headline Actual | 2,701,576.01 |
| Target | 2,890,994.04 |
| Matched Actual | 2,699,445.98 |
| Untargeted GMV | 2,130.03 |
| Comparable signed Gap | −191,548.06 |
| Sum of month/category shortfalls | 507,765.33 |
| Positive offsets | 316,217.27 |

Both bridges reconcile to the cent: `2,890,994.04 − 191,548.06 = 2,699,445.98` and `316,217.27 − 507,765.33 = −191,548.06`. Subtracting Target from headline Actual would include untargeted categories and answer a different question.

Target version: `snapshot-v1-77136e836085b891336c`. Target CSV SHA256: `988c3dd301d253109619e9ce6b5f7bc0c3c221f836bb9c3865a22a5f7f4dd21f`; month CSV: `38155219462e0ef5a9ddec2842950c15b526ca560952a50879e0b071da70e04c`. Generated full-data bundles and diagnostic outputs remain local and excluded from Git.

Two fresh bundles produced identical seed bytes and target versions. Two full builds produced identical sorted-row digests across 14 Gold/intermediate/seed relations, and the independent checker returned identical totals. Manifest run timestamps differ as intended.

## Commands

Copy the original warehouse once, in PowerShell from the repository root. Refuse an existing destination before copying:

```powershell
New-Item -ItemType Directory -Path data/ci/m4-snapshot-full -Force | Out-Null
if (Test-Path data/ci/m4-snapshot-full/sales.duckdb) { throw 'Destination exists' }
Copy-Item data/warehouse/sales.duckdb data/ci/m4-snapshot-full/sales.duckdb
```

The following ran inside the existing Docker runtime with the repository mounted at `/app`. The isolated copy already contained the audited Bronze and Silver inputs. Choose a new bundle directory for another run:

```bash
export DBT_DUCKDB_PATH=data/ci/m4-snapshot-full/sales.duckdb
python scripts/generate_olist_targets.py --db-path "$DBT_DUCKDB_PATH" --output-dir data/processed/olist/m4-fixed-snapshot-v3
export DBT_OLIST_SEED_DIR=../data/processed/olist/m4-fixed-snapshot-v3
dbt build --project-dir dbt --profiles-dir . --target-path /tmp/m4-full-v3 --log-path /tmp/m4-full-logs-v3 --indirect-selection cautious --select 'stg_olist_*' 'int_olist_*' tag:olist_core tag:olist_targets --vars '{olist_date_end: "2018-07-31"}'
python scripts/check_olist_targets.py --data-dir data/raw/olist --db-path "$DBT_DUCKDB_PATH" --bundle data/processed/olist/m4-fixed-snapshot-v3
```

## Handoff

M4 acceptance covers models, fixed-snapshot targets, independent amounts, boundary cases and repeatability. M5 will add the single run entry point, checked Gold exports and publication quality gate. No Olist export pipeline, BI page or M5 implementation is included here. Review and merge the M4 PR before starting M5 from main.
