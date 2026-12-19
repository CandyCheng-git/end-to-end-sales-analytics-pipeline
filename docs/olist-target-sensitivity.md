# Olist simulated-target sensitivity

Compare **0%, 5% and 10% target uplifts** against the same three-month delivered-GMV baseline. Use the results to see which category follow-ups stay near the top and how much the shortfall depends on the chosen target.

The script reads the existing Olist Bronze/Silver warehouse, checks actuals against the original CSVs and writes local analysis files. It leaves the warehouse unchanged. Gold models, official target seeds and Power BI remain separate planned work.

## Prerequisites

- Python 3.12 with `duckdb>=1.3,<2`; the existing `environment.yml` includes it. Tests also require `pytest>=8,<10`, already installed by the Python CI workflow.
- The original locally acquired Olist CSVs under `data/raw/olist/`, and the corresponding audited ingestion and M3 Silver models in `data/warehouse/sales.duckdb`. See the repository README for ingestion and Silver build instructions.
- The four required sources are orders, order items, products and category translation, with their ingestion audit rows, staging models and `analytics.int_olist_products_enriched`. Payments and reviews are not joined to items.
- Close GUI clients holding a write lock on the warehouse. The analysis opens it with `read_only=True`; it neither creates nor refreshes warehouse tables.

Run commands from the repository root. Activate the project environment for local Python commands; Docker uses the image's Python environment.

## Run a comparison

Explicitly choose the first of three evaluation months. The preceding three calendar months are the baseline. The following PowerShell example selects February–April 2018 as baseline and May–July 2018 as evaluation:

```powershell
python scripts/analyze_olist_sensitivity.py `
  --evaluation-start 2018-05 `
  --coverage-note "Historical snapshot: Feb-Jul have daily activity; Aug tail and sparse Sep-Oct excluded. External source completeness and delivery-cohort finality unconfirmed." `
  --output-dir data/processed/olist/sensitivity-run-1
```

The default warehouse and CSV paths can be overridden:

```powershell
python scripts/analyze_olist_sensitivity.py --help
python scripts/analyze_olist_sensitivity.py --warehouse data/warehouse/sales.duckdb --raw-dir data/raw/olist --evaluation-start 2018-05 --coverage-note "Record selection evidence and limitations here" --output-dir data/processed/olist/sensitivity-run-2
```

Choose periods before looking at scenario results. The example excludes the historical snapshot's sharp late-August drop and sparse September–October records. Assess a new snapshot separately: month-boundary records and daily activity do not prove extraction completeness or final delivery status.

`--coverage-note` must record selection evidence and limitations. A nonblank note does not certify coverage. The script rejects months absent from the source rather than choosing a different window. Review day counts, first/last purchases and delivered counts in `coverage.csv`; missing days are neither filled nor automatically classed as extraction failures. Outputs are marked **Share with caveats**. Official target generation still requires confirmed coverage under the metric definitions.

## Run with Docker Compose

Start Docker Desktop with its Linux engine (or use Docker Engine with Compose), then run this PowerShell command from the repository root. It uses the same existing local CSVs and Bronze/Silver warehouse as the native Python command:

```powershell
docker compose run --rm --build pipeline python scripts/analyze_olist_sensitivity.py `
  --evaluation-start 2018-05 `
  --coverage-note "Historical snapshot: Feb-Jul have daily activity; Aug tail and sparse Sep-Oct excluded. External source completeness and delivery-cohort finality unconfirmed." `
  --output-dir data/processed/olist/sensitivity-docker-run-1
```

`--build` puts the current script in the image. The first build downloads the base image and installs Conda dependencies; later builds can reuse cached layers. `--rm` removes the container when it exits. The supplied Python command replaces the service's default synthetic ingestion/dbt/export command.

Compose mounts `./data` at `/app/data`, so the command reads local inputs and leaves exports in `data/processed/olist/sensitivity-docker-run-1/` on the host. DuckDB is opened read-only; the mount is writable for exports. Local data and private notes are excluded from the image. Use a new output directory for each run and close competing warehouse writers.

The Python environment on the host is not needed for this Docker run. If Docker reports that its engine/pipe is unavailable, start the Linux engine and confirm that `docker version` reports both client and server. If it cannot find the script, rebuild the image from the current checkout.

### Compare Docker and native Python outputs

Use the same code, CSV snapshot, warehouse, selection and coverage note for both runs, with different output directories. Compare parsed JSON and CSV records rather than raw cross-platform file checksums: Windows and Linux can produce different text line endings. Execution timestamps, runtime versions and manifest output checksums are metadata, not analysis results.

This PowerShell example compares `sensitivity-run-1/` with the Docker output. Change the first path if your native run is elsewhere. It checks all result records, five CSV exports, SQL and shared provenance fields, and exits nonzero on a mismatch.

```powershell
@'
import csv, json, sys
from pathlib import Path

native, container = map(Path, sys.argv[1:])
def load_json(root, name):
    return json.loads((root / name).read_text(encoding="utf-8-sig"))
def load_csv(root, name):
    with (root / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)

if load_json(native, "results.json") != load_json(container, "results.json"):
    raise SystemExit("Analysis results differ")
for name in ["category_scenarios.csv", "scenario_summary.csv", "rank_movements.csv",
             "actual_only.csv", "coverage.csv"]:
    if load_csv(native, name) != load_csv(container, name):
        raise SystemExit(f"CSV records differ: {name}")
if (native / "monthly_actuals.sql").read_text() != (container / "monthly_actuals.sql").read_text():
    raise SystemExit("Monthly SQL differs")
left, right = [load_json(root, "manifest.json") for root in [native, container]]
for key in ["script_sha256", "analysis_version", "target_versions", "baseline_months",
            "evaluation_months", "uplift_pct", "simulated_targets", "coverage_note", "sources",
            "warehouse_sha256_before", "warehouse_sha256_after"]:
    if left[key] != right[key]:
        raise SystemExit(f"Provenance differs: {key}")
if left["warehouse_sha256_before"] != left["warehouse_sha256_after"]:
    raise SystemExit("Warehouse changed")
print("All analysis results, CSV records and shared provenance match.")
'@ | python - data/processed/olist/sensitivity-run-1 data/processed/olist/sensitivity-docker-run-1
```

The comparison needs only Python's standard library. Build the image from the same physical checkout so script hashes and analysis versions match. Different source-file line endings in a separate checkout can change those hashes.

### Verified local Docker execution

On 2026-12-19 (Australia/Sydney), the command above ran the full local snapshot on Docker Desktop's Linux engine. Native Windows Python 3.12.15 and container Python 3.12.16 both used DuckDB 1.5.6. All 12 scenario summaries, 864 category rows/ranks, 12 rank comparisons, five CSV exports, SQL and shared provenance matched. Execution times and Python versions differed.

The warehouse SHA256 stayed unchanged. A container started without data mounts confirmed that the image contained no private notes, original CSVs, warehouse or processed outputs. Inputs came from the runtime mount; outputs stayed on the host and remain Git-ignored. This was a local full-data run, separate from fixture CI and subject to the coverage limits above.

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

Missing classifications use the reserved `__MISSING_SOURCE_CATEGORY__` key after a collision check. Treat that bucket as a data quality follow-up. Untranslated categories keep their source key as label; grouping always uses the source key.

Ranks use competition ranking (`1, 2, 2, 4`); ties display in category-key order. Top-k overlap uses rank ≤ k, so a boundary tie can include more than k categories; comparison JSON includes each set's size. Rank movement statistics include only categories with positive shortfall in both scenarios; new shortfalls are listed separately. Comparisons are produced for each month and the whole evaluation period. Monthly top-three membership can differ from the period top three.

## Outputs and reruns

The default destination is `data/processed/olist/sensitivity/`. Use a new named directory for each run: an existing destination is rejected even when empty. After input checks, the script writes files to a sibling temporary directory, then renames the complete directory into place. A validation failure returns nonzero without publishing a new output directory.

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

The manifest marks targets as simulated and assigns a version to each uplift. It does not load targets into the warehouse. With the same inputs, selection and code, metric files and analysis version repeat; execution time changes. Changing the code changes the analysis version.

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

The existing `.github/workflows/unit-tests.yml` installs DuckDB/pytest and runs the tests. CI uses synthetic fixtures; verify full-data results locally against reviewed evidence before sharing.

## Repository boundaries

Git and Docker exclude `data/raw/olist/`, `data/warehouse/`, `data/processed/` and `private-notes/`. Keep exports under the ignored processed directory, and check exclusions if using a custom path. Commit code, tests and documentation, not credentials, source rows, warehouses or private reports.

Stable rankings apply to the tested snapshot, window and uplifts. Raising a target can increase shortfall without any change in actual sales. This comparison cannot identify causes, choose an optimal target or establish achievable growth or recoverable revenue. Review source completeness, delivery maturity, seasonality, category mix and missing classifications separately.
