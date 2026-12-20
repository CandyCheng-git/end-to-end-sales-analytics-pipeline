# M5 repeatable Olist run and checked exports

`scripts/run_olist.py` loads the pinned Olist snapshot, builds Gold and exports checked CSVs. It was built on `codex/m5-checked-olist-run` from `main@f65084c959bc86094593422f5810dad7c370e62d`. Power BI is planned for M6.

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

The default lock, `config/olist_fixed_snapshot.json`, pins Kaggle version 2 / artifact `2669146`, baseline February–April 2018 and evaluation May–July. Targets are baseline monthly mean GMV ×1.05, rounded half up to BRL 0.01 and labelled **Simulated targets — fixed historical snapshot**. These are fixed demonstration periods. Upstream completeness, extraction/status cutoffs and final delivery outcomes remain unconfirmed; `source_coverage_confirmed=false`. See the [metric contract](metric_definitions.md).

Use `--data-dir`, `--snapshot-lock` and `--output-root` to set paths. Synthetic fixtures use their own lock; Olist runs check the pinned release identity and periods. The output root must be below `data/processed/` or `data/ci/`, separate from sources. CI uses synthetic data. Full source checks run locally.

## Execution and publication

The script checks all nine CSV headers, row counts, byte sizes and hashes, then creates a new warehouse and runs:

1. Bronze ingestion with audit records, followed by the Silver dbt build.
2. Target generation and bundle checks against the source lock, latest load, Bronze contents and independently calculated Silver baseline.
3. Target seed and full Silver/core Gold/target dbt build, extending the date dimension through July 31.
4. Independent Decimal reconciliation of CSV monthly amounts, targets, performance keys, totals, ratios and date coverage.
5. CSV export and read-back checks against Gold, plus independent totals, lookup keys, source quality counts, category labels and selected item traces.
6. A final check of sources, lock, target bundle and code hashes before publication.

dbt runs with `--warn-error`. A nonzero exit, empty results or any status other than success/pass stops the run. Python assertions must be enabled for the independent checker. The script sets its warehouse and relative seed paths; `data/warehouse/sales.duckdb` stays unchanged.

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

After validation, the script renames `.pending-<run_id>` to the release directory and uses `os.replace` to switch `current.json` on the same filesystem. Previous releases remain available. A failed run returns nonzero and keeps the old pointer. If replacing the pointer fails after the rename, the complete new release may remain unreferenced; readers still use the old one.

The manifest records source and target versions, runtime and code hashes, dbt commands and result hashes, export columns and checksums, reconciliation results and limitations. Recorded dbt commands contain the staging paths used during execution; their files move with the release. Run IDs, timestamps, audit records and paths change on rerun. Sorted exports and target seeds must have identical bytes.

## Export contract version 1

All CSVs are UTF-8 without BOM, comma separated, LF terminated and header first. Field order and types are recorded in `csv_contracts` in the manifest and defined by `CONTRACTS` in `scripts/export_olist.py`. Values containing commas/newlines use CSV quoting. Dates are source-calendar ISO `YYYY-MM-DD`; BRL amounts have exactly two decimals without grouping or scientific notation. Ratios are decimal fractions rounded half up to 12 decimal places, so `2.000000000000` means 200%. Booleans are lowercase `true`/`false`; integers have no decimal point. NULL is the literal `\N`; an empty string remains an empty string. Text equal to the reserved NULL token is rejected. Monetary values that would lose precision are rejected.

| File | Grain and ordered fields |
| --- | --- |
| `performance.csv` | Evaluation month/category: `month_start`, `category_key`, `observed_actual_gmv_brl`, `actual_gmv_brl`, `target_gmv_brl`, `gap_brl`, `achievement_ratio`, `shortfall_brl`, `positive_offset_brl`, `has_actual_row`, `has_target`, `comparison_eligible`, `snapshot_month_available`, `source_coverage_confirmed`, `is_simulated`, `target_identity_matches`, `snapshot_id`, `target_version` |
| `dates.csv` | One row per date in Gold: `date_day`, `month_start`, `year_number`, `month_number`, `day_number`; includes every evaluation day |
| `categories.csv` | One row per Gold category key: `category_key`, `product_category_name`, `product_category_name_english`, `category_mapping_status`; includes missing/untranslated classifications |
| `quality_summary.csv` | One scope row: snapshot/version/label, all Gold performance totals, then source rows, order/item counts, missing/untranslated product counts, delivered-order item/payment exceptions and signed/absolute payment differences; exact order in the manifest |

Performance totals cover the evaluation period. Source rows, product counts and order/payment diagnostics cover the **whole snapshot**. The quality summary reports source payment differences and other retained anomalies; failing tests stop publication. `item_trace.json` traces one delivered source item per selected month with activity through Silver and Gold to its evaluation export cell. The selection is deterministic. Baseline items support target inputs and stay outside evaluation actuals.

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

Check the manifest hash against `current.json`, then file hashes against the manifest. Load all four CSVs from that release. Convert `\N` to null before assigning date/decimal/boolean types. Join on category keys and `month_start`; English names are labels. Filter to whole evaluation months and categories, and display the simulated label and coverage limitation. BI refresh is still untested and belongs to M6.

On failure, keep consuming the existing `current.json`; inspect the command's output, fix the input or environment and rerun the same command. Do not merge individual files from different releases. The runner removes its failed candidate and lock on ordinary exceptions. Capture stdout/stderr if failed-run diagnostics are needed after cleanup. A killed process or machine interruption can leave `.run.lock` and `.pending-*`; confirm no writer is running before removing those stale local files. Never remove the release referenced by `current.json`. Retained history has no automatic garbage collection.

## Validation evidence

The following local checks ran on 2026-12-20. Earlier model checks are in the [M4 notes](olist-m4-target-execution-notes.md). Source data and generated results stay out of Git. CI retains the Silver/core/target rejection cases and synthetic regression, with `scripts/ci_olist_run.py` added for M5.

The local Docker runtime had the repository mounted at `/app` and networking disabled: Python 3.12.16, DuckDB 1.5.6, dbt Core 1.12.8 and dbt-duckdb 1.12.0. CI uses the versions pinned in its workflow.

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

The quality summary reports 610 products missing categories, 13 with unmapped translations, one delivered order missing payments and 569 delivered orders with nonzero comparable payment differences (signed BRL 2,831.48; absolute 3,233.00). These counts and amounts were independently checked against the CSVs and cover the whole snapshot.
