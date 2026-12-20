# M5 repeatable Olist run and checked exports

Implemented from merged `main@f65084c959bc86094593422f5810dad7c370e62d` on `codex/m5-checked-olist-run`. This milestone adds a single local entry point and a checked export handoff. The report and Power BI measures remain M6.

## Run

Place the nine CSVs in `data/raw/olist/`, then run from the repository root with a Linux Docker engine:

```powershell
docker compose build pipeline
docker compose run --rm pipeline python scripts/run_olist.py
```

Or use the repository's Conda environment with Python, DuckDB and dbt on PATH:

```bash
python scripts/run_olist.py
```

The default lock is `config/olist_fixed_snapshot.json`. It pins Kaggle version 2 / artifact `2669146`, baseline February–April 2018 and evaluation May–July. Targets are baseline monthly mean GMV ×1.05, rounded half up to BRL 0.01. They retain **Simulated targets — fixed historical snapshot** and `source_coverage_confirmed=false`. Upstream completeness, extraction/status cutoffs and final delivery outcomes remain unconfirmed. These are not the latest certified complete months. See the [metric contract](metric_definitions.md).

`--data-dir`, `--snapshot-lock` and `--output-root` accept explicit paths. Alternate locks support synthetic fixture validation; the Olist release identity and comparison periods cannot be changed by relabelling that release. The output root must be a descendant of `data/processed/` or `data/ci/`, separate from sources. Full original-source validation stays local; no source download is part of CI.

## Execution and publication

The entry point checks all nine headers, row counts, byte sizes and hashes before creating a candidate. Each run uses a new warehouse, with these steps:

1. Audited Bronze ingestion and a required Silver dbt build.
2. Existing target generator and bundle verification against the locked sources, latest complete load, exact Bronze contents and independent Silver baseline.
3. Explicit target seed and full Silver/core Gold/target dbt build, extending the date dimension through July 31.
4. Existing independent Decimal checker: original CSV monthly amounts, targets, performance key union, totals, ratios and date coverage.
5. Fixed CSV export, read-back equality with Gold, unique keys and lookup coverage, export totals against independent CSV calculations, raw-source quality diagnostics/category labels and selected item traces.
6. Final source/lock, target bundle and code-hash checks, then release publication.

dbt runs with `--warn-error`; nonzero exit, empty results or any status other than success/pass rejects the candidate. Independent Python assertions are required, so optimized Python is refused. The runner sets its own warehouse and relative seed paths. It never opens `data/warehouse/sales.duckdb` for writing.

The default root is `data/processed/olist/m5/`. A successful run has:

```text
current.json
releases/<run_id>/
  manifest.json
  snapshot-lock.json
  sales.duckdb
  targets/{manifest.json,seed_olist_sales_targets.csv,seed_olist_snapshot_months.csv}
  exports/{performance.csv,dates.csv,categories.csv,quality_summary.csv,item_trace.json}
  silver/, seed/, gold/             # dbt artifacts and separate *-logs/ directories
```

A private `.pending-<run_id>` directory is renamed to the release only after validation. `os.replace` then switches the one `current.json` pointer on the same filesystem. Previous releases are retained; files are never copied over a live export set. A failure returns nonzero and leaves the previous pointer unchanged. If pointer replacement fails after the directory rename, a complete unreferenced release may remain; consumers still use the old pointer. There is no cross-filesystem publication or scheduled orchestration.

The manifest records the run, source lock, target version, runtime/code hashes, exact dbt commands and result-artifact hashes, export contracts/checksums, independent reconciliation and limitations. dbt commands retain the original staging paths as execution evidence; those paths move with the release. Run IDs, timestamps, warehouse audit data and execution paths differ on rerun; ordered export bytes and target seed bytes must match.

## Export contract version 1

All CSVs are UTF-8 without BOM, comma separated, LF terminated and header first. Field order and types are recorded in `csv_contracts` in the manifest and defined by `CONTRACTS` in `scripts/export_olist.py`. Values containing commas/newlines use CSV quoting. Dates are source-calendar ISO `YYYY-MM-DD`; BRL amounts have exactly two decimals without grouping or scientific notation. Ratios are decimal fractions rounded half up to 12 decimal places, so `2.000000000000` means 200%. Booleans are lowercase `true`/`false`; integers have no decimal point. NULL is the literal `\N`; an empty string remains an empty string. Text equal to the reserved NULL token is rejected. Monetary values that would lose precision are rejected.

| File | Grain and ordered fields |
| --- | --- |
| `performance.csv` | Evaluation month/category: `month_start`, `category_key`, `observed_actual_gmv_brl`, `actual_gmv_brl`, `target_gmv_brl`, `gap_brl`, `achievement_ratio`, `shortfall_brl`, `positive_offset_brl`, `has_actual_row`, `has_target`, `comparison_eligible`, `snapshot_month_available`, `source_coverage_confirmed`, `is_simulated`, `target_identity_matches`, `snapshot_id`, `target_version` |
| `dates.csv` | One row per date in Gold: `date_day`, `month_start`, `year_number`, `month_number`, `day_number`; includes every evaluation day |
| `categories.csv` | One row per Gold category key: `category_key`, `product_category_name`, `product_category_name_english`, `category_mapping_status`; includes missing/untranslated classifications |
| `quality_summary.csv` | One scope row: snapshot/version/label, all Gold performance totals, then source rows, order/item counts, missing/untranslated product counts, delivered-order item/payment exceptions and signed/absolute payment differences; exact order in the manifest |

Quality performance totals use the evaluation scope. Source rows, product counts and order/payment diagnostics use the **whole snapshot**, not just the evaluation period. Nonzero source payment differences and retained source anomalies are disclosed, not forced to zero. They differ from test failures, which prevent publication. `item_trace.json` records one deterministic delivered source item per selected month with activity, checked through Silver and Gold to its evaluation export cell. Baseline items support target inputs and do not appear as evaluation actual rows.

Missing targets remain NULL, target-only cells have zero actual only when the declared snapshot month is available, and a zero target has NULL achievement. The gate rejects unavailable target months. Headline Actual includes untargeted categories; Gap/Achievement use matched categories. Do not subtract Target from headline Actual or average row ratios. Recompute filtered ratios from matched amounts and retain untargeted GMV and coverage flags.

## Refresh handoff and failure recovery

Resolve the pointer once before loading any file. For example, in PowerShell:

```powershell
$releaseRoot = 'data/processed/olist/m5'
$published = Get-Content -Raw "$releaseRoot/current.json" | ConvertFrom-Json
$releasePath = Join-Path $releaseRoot $published.release
Get-Content -Raw (Join-Path $releasePath 'manifest.json')
Get-ChildItem (Join-Path $releasePath 'exports')
```

Check the manifest hash against `current.json`, then the file hashes against the manifest. Load all four CSVs from that same resolved release. Convert `\N` to null before assigning date/decimal/boolean types. Use category keys and `month_start` for joins; English names are labels. Filter to whole evaluation months/categories. Keep the simulated label and unconfirmed-coverage limitation visible. This defines the handoff; no BI report or refresh has been built or verified in M5.

On failure, keep consuming the existing `current.json`; inspect the command's output, fix the input or environment and rerun the same command. Do not merge individual files from different releases. The runner removes its failed candidate and lock on ordinary exceptions. Capture stdout/stderr if failed-run diagnostics are needed after cleanup. A killed process or machine interruption can leave `.run.lock` and `.pending-*`; confirm no writer is running before removing those stale local files. Never remove the release referenced by `current.json`. Retained history has no automatic garbage collection.

## Validation evidence

The validation results below are recorded after executing the implementation, separately from historical [M4 evidence](olist-m4-target-execution-notes.md). Full-source inputs and generated evidence remain excluded from Git. Fixture CI retains the earlier Silver/core/target rejection cases and the synthetic regression, and adds `scripts/ci_olist_run.py`.

Local execution on 2026-12-20 used the existing Docker runtime with the repository bind-mounted at `/app` and networking disabled: Python 3.12.16, DuckDB 1.5.6, dbt Core 1.12.8 and dbt-duckdb 1.12.0. CI uses its own pinned versions; these local results do not claim a remote CI run.

| Executed check | Observed result |
| --- | --- |
| `python -m pytest -q` | 105 passed, including formatting/precision, version/period rejection, publication fault injection, concurrent-writer refusal and failed/empty/skipped dbt receipts |
| `python scripts/ci_olist_run.py` | Two identical fixture export sets; each run Silver `PASS=82`, seed `PASS=3`, Gold `PASS=155`, with no warnings/errors |
| Fixture CLI failures | Missing file, malformed row, changed source hash, false coverage claim and a negative required amount returned nonzero; the amount failed `olist_core_source_quality`; previous pointer and every previous-release file stayed unchanged |
| Export/Gold corruption | Four truncated CSVs plus wrong export key, amount, version and NULL ratio rejected; independent checker rejected wrong Gold keys and amounts |
| Synthetic regression, isolated local warehouse | `PASS=23 WARN=0 ERROR=0`; four exported daily amounts matched 190.30, 74.00, 147.80 and 142.40 |
| Two full original-source runs | Each ingested nine files / 1,550,922 rows, then Silver `PASS=82`, seed `PASS=3`, Gold `PASS=155`; independent raw CSV reconciliation and export read-back passed |
| Full rerun identity | Four CSVs, six-item trace JSON and both target seeds were byte-identical; source/target identity and independent totals matched |

The full runs used this command twice from the repository root in PowerShell:

```powershell
docker run --rm --network none --mount "type=bind,source=$((Get-Location).Path),target=/app" end-to-end-sales-analytics-pipeline-pipeline:latest python scripts/run_olist.py --output-root data/processed/olist/m5-final-acceptance
```

Both successful releases remain local under that output root. The original warehouse SHA256 before/after remained `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9`; all nine raw source fingerprints still matched the lock. Full exports contain 218 performance rows, 774 dates, 74 category keys, one quality summary and six selected item traces. The checker reconciled all 1,273 observed all-period actual cells and 216 target cells, not just the exported evaluation period.

May–July export totals match M4: headline Actual BRL 2,701,576.01; Target 2,890,994.04; matched Actual 2,699,445.98; untargeted GMV 2,130.03; Gap −191,548.06; shortfalls 507,765.33; offsets 316,217.27. The bridges reconcile to the cent. Target version remains `snapshot-v1-77136e836085b891336c`. The performance CSV SHA256 is `791ac7d319a0ff6e82d4586f819b5cf45bfde3a66971e6182dbc72f16d392448`.

The quality summary independently retained 610 products missing categories, 13 with unmapped translations, one delivered order missing payments and 569 delivered orders with nonzero comparable payment differences (signed BRL 2,831.48; absolute 3,233.00). These are whole-snapshot observations with the upstream limitations above. M5 validates the local snapshot and handoff; it does not certify source coverage, final delivery status or BI measures.
