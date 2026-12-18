# Olist simulated-target sensitivity

Compare **0%, 5% and 10% uplifts** on the same preceding three-month delivered-GMV baseline. The analysis measures how category shortfalls, positive offsets, achievement and follow-up rankings change when the target assumption changes. It does not estimate an optimal or achievable growth rate.

This is a standalone read-only analysis of the existing Olist Bronze/Silver warehouse. It does not build Gold, generate an official target seed, run dbt or mark the planned Power BI report complete. No original Olist data or local analysis outputs are committed with this feature.

## Prerequisites

- Python 3.12 with `duckdb>=1.3,<2`; the existing `environment.yml` includes it. Tests also require `pytest>=8,<10`, already installed by the Python CI workflow.
- The original locally acquired Olist CSVs under `data/raw/olist/`, and the corresponding audited ingestion and M3 Silver models in `data/warehouse/sales.duckdb`. See the repository README for ingestion and Silver build instructions.
- The four sources used here are orders, order items, products and category translation. The analysis requires their ingestion audit rows, staging models and `analytics.int_olist_products_enriched`. It does not join payments or reviews to items.
- Close GUI clients holding a write lock on the warehouse. The analysis opens it with `read_only=True`; it neither creates nor refreshes warehouse tables.

Run all commands below from the repository root, with the project's Python environment active. There are no machine-specific Python paths or dependencies on local private notes.

## Run a comparison

Explicitly choose the first of three evaluation months. The preceding three calendar months are the baseline. The following PowerShell example selects February–April 2018 as baseline and May–July 2018 as evaluation:

```powershell
python scripts/analyze_olist_sensitivity.py `
  --evaluation-start 2018-05 `
  --coverage-note "Historical snapshot: Feb-Jul have daily observations; Aug tail and sparse Sep-Oct excluded. External completeness and cohort finality are unconfirmed." `
  --output-dir data/processed/olist/sensitivity-run-1
```

The default warehouse and CSV paths can be overridden:

```powershell
python scripts/analyze_olist_sensitivity.py --help
python scripts/analyze_olist_sensitivity.py --warehouse data/warehouse/sales.duckdb --raw-dir data/raw/olist --evaluation-start 2018-05 --coverage-note "Record selection evidence and limitations here" --output-dir data/processed/olist/sensitivity-run-2
```

These are **explicit, exploratory period choices**. Calendar-month boundaries and daily activity do not independently establish extraction completeness or final delivery status. The historical snapshot's late-August activity falls sharply, and September–October contain sparse non-delivered records; the example avoids that tail. A different snapshot needs its own documented assessment. Do not copy the note as evidence for uninspected data.

`--coverage-note` is required and cannot be blank. It records the analyst's evidence and limitations; it is not a certification flag. The program rejects selected months absent from the source and never silently chooses a different window. `coverage.csv` reports observed day counts, first/last purchase dates and delivered counts across all source months. Missing calendar days require review; they are not automatically imputed or interpreted as extraction failures. All outputs carry a **Share with caveats** assessment. Formal target generation still requires the metric contract's coverage confirmation.

## Metrics and ranking

| Item | Definition |
| --- | --- |
| Actual | Delivered-only item `price`, BRL, excluding freight; grouped by source-local purchase month and original category key |
| Monthly target | `ROUND_HALF_UP(sum(baseline category GMV) / 3 * (1 + uplift), 2)`; fixed for all three evaluation months |
| Gap | Actual minus target, on the matched category set |
| Monthly shortfall | `max(monthly target - monthly actual, 0)` |
| Follow-up priority | Sum monthly shortfalls by category, then rank descending; only positive shortfalls have a rank |
| Positive offset | Sum `max(monthly actual - monthly target, 0)` |
| Achievement % | Matched actual / target × 100; null for zero target; may exceed 100% |
| Period-net shortfall | `max(sum(target) - sum(actual), 0)` per category; a separate diagnostic allowing cross-month offsets, not the ranking measure |

Prices and totals use exact integer cents. Targets are rounded **once per category per month**, then added for the evaluation window. The 0% scenario means the unadjusted historical average, not zero targets. The 5% scenario means 5% above that average, not compounded monthly growth.

Categories observed in the baseline form the same target universe in all three scenarios. A category missing transactions in an accepted covered month has zero actual; the baseline average still divides by three. Evaluation-only categories are preserved in `actual_only.csv`, excluded from matched achievement and shortfall ranking, and included in headline actual. Zero-price baseline categories are retained, with null achievement for zero targets.

The non-colliding `__MISSING_SOURCE_CATEGORY__` bucket preserves missing classifications; it is a data quality follow-up item. Untranslated categories retain their source key and fall back to that label. English labels never determine grouping.

Ranks use competition ranking (`1, 2, 2, 4`); ties display in category-key order. Top-k overlap uses rank ≤ k, so a boundary tie can include more than k categories; comparison JSON includes each set's size. Rank movement statistics include only categories with positive shortfall in both scenarios; new shortfalls are listed separately. Comparisons are produced for each month and the whole evaluation period. Monthly top-three membership can differ from the period top three.

## Outputs and reruns

The default destination is `data/processed/olist/sensitivity/`. Prefer a named directory for each run. **An existing destination is rejected**, even if empty; choose a new name for a rerun. Existing results are not overwritten. Inputs are fully checked before output publication, and files are staged in a sibling temporary directory before the completed directory is renamed into place. On validation failure, the command returns nonzero and no new success directory is published.

| File | Contents |
| --- | --- |
| `manifest.json` | UTC execution time, runtime/code versions, source hashes and audit counts, selected periods, coverage note, simulated target versions, before/after warehouse hash, output checksums and caveats |
| `results.json` | All category rows, scenario summaries, rank comparisons/movements and evaluation-only actuals |
| `category_scenarios.csv` | Monthly and `ALL` category metrics; monetary columns ending in `_cents` are integer BRL cents |
| `scenario_summary.csv` | Monthly and `ALL` totals; `_brl` columns are decimal BRL without thousands separators |
| `rank_movements.csv` | Changed ranks, including entry into shortfall with a blank prior rank |
| `actual_only.csv` | Evaluation-only categories, with no invented targets; header-only when none exist |
| `coverage.csv` | Observed source-month activity diagnostics |
| `monthly_actuals.sql` | The source Silver monthly-GMV query |

The manifest marks every target as simulated and gives each uplift a separate version. No versions are loaded into the warehouse. For unchanged input, selection and code, metric files and analysis version are deterministic; execution time in the manifest changes. An upgrade to the analysis code changes its version. These are analytical artifacts, not official business budgets or net-revenue figures.

The program validates:

1. Current CSV SHA256/bytes against the latest ingestion audit, plus Bronze/Silver/audit/parsed row counts.
2. Non-null unique Silver keys, unique enriched-product keys and preserved item grain with no missing parents or invalid required money/date values.
3. **Every source month/category actual** against a separate standard-library CSV/Decimal calculation, not another warehouse query.
4. Each uplift's category targets and monthly-shortfall sums against an independent SQL calculation.
5. `Target - Shortfall + Positive offsets = matched Actual`, and `matched Actual + actual-only = headline Actual`.
6. Nondecreasing category shortfalls as uplift increases, and unchanged input hashes during the run.

Counts and totals are read from the current inputs; the code does not hard-code historical Olist row counts or require one particular snapshot hash. UTC is set on the DuckDB connection for unambiguous audit timestamps; purchase-month attribution remains in the source calendar.

## Tests and CI

```powershell
python -m pytest tests/test_target_sensitivity.py -q
python -m pytest -q
```

The tests generate small CSVs and an isolated temporary DuckDB warehouse. They exercise rounding, cross-month offsets, ties, target-only/actual-only/zero-target categories, missing classifications, unmapped labels, cancelled-order exclusion, new shortfall thresholds, empty optional CSV exports, CLI validation, repeatability, existing-output protection and failures caused by source hash changes, Silver value changes or join fanout. They also check the warehouse hash is unchanged.

The existing `.github/workflows/unit-tests.yml` runs these tests automatically through `pytest`; it installs the required DuckDB and pytest dependencies. **CI uses synthetic fixtures, not the original Olist CSVs.** A green CI run is not evidence that GitHub processed the complete historical snapshot. A local full-data comparison should separately reconcile results to previously reviewed local evidence before sharing.

## Repository boundaries

Commit the analysis script, generated-fixture tests and this usage document. `data/raw/olist/`, `data/warehouse/`, `data/processed/` and `private-notes/` are ignored by Git and excluded from Docker's build context. Keep analysis outputs inside the ignored processed directory; custom output locations require the same care. No credentials, original rows, warehouse files or private analysis reports belong in the commit.

Interpret stable priorities only within the tested snapshot, selection and uplift range. A larger shortfall caused by a higher target is not evidence of deteriorating actual sales. Sensitivity does not establish sales causes, the optimal target, achievable growth or recoverable revenue. Source completeness, delivery maturity, seasonality, category mix and missing-category quality remain separate limitations.
