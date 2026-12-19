# M1 profiling run

**Project:** End-to-End Sales Analytics Pipeline  
**Dataset:** [Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)  
**Run date:** 2026-10-25, using local PowerShell and Docker.

**Result:** Source profiling completed. Commands and outputs below are the recorded M1 run; Bronze ingestion and Silver models were added in later milestones.

## Environment and data handling

- Windows, VS Code PowerShell, Docker Compose, Miniforge/Conda Python 3.12 in container, pandas.
- The run used **9 CSV files** under `data/raw/olist/`.
- The local `.gitignore` excluded `data/raw/olist/` (`git check-ignore -v` passed); the local `.dockerignore` was changed to exclude the same folder and the build context decreased from **126.26 MB** to **1.66 kB**.
- The Docker Compose bind mount `./data:/app/data` exposes local CSVs at `/app/data/raw/olist/` at runtime.
- Never commit raw CSV files, Kaggle tokens or other credentials. `data/processed/` reports remain local unless deliberately reviewed for publication.

## A. Full source profile

**Reusable source script:** [`scripts/profile_olist.py`](../scripts/profile_olist.py)

Run from the project root:

```powershell
docker compose build
docker compose run --rm pipeline python scripts/profile_olist.py
Get-ChildItem .\data\processed\olist\
Get-Content .\data\processed\olist\olist_profile.md -TotalCount 60
```

Observed script output:

```text
Profiled olist_orders_dataset.csv: 99,441 rows, 8 columns
Profiled olist_order_items_dataset.csv: 112,650 rows, 7 columns
Profiled olist_order_payments_dataset.csv: 103,886 rows, 5 columns
Profiled olist_order_reviews_dataset.csv: 99,224 rows, 7 columns
Profiled olist_customers_dataset.csv: 99,441 rows, 5 columns
Profiled olist_products_dataset.csv: 32,951 rows, 9 columns
Profiled olist_sellers_dataset.csv: 3,095 rows, 4 columns
Profiled olist_geolocation_dataset.csv: 1,000,163 rows, 5 columns
Profiled product_category_name_translation.csv: 71 rows, 2 columns

Wrote profiling outputs to data/processed/olist
Report: data/processed/olist/olist_profile.md
```

Generated (local, Git-ignored): `olist_profile.md`, `olist_files_profile.csv`, `olist_column_nulls.csv`, `olist_key_checks.csv`, `olist_relationship_checks.csv`.

## B. Unmapped categories (PowerShell)

These commands read the original product CSV:

```powershell
$products = @(Import-Csv .\data\raw\olist\olist_products_dataset.csv)
"Products loaded: $($products.Count)"

$missingCategories = @(
    "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos"
)

$products |
    Where-Object { $_.product_category_name -in $missingCategories } |
    Group-Object product_category_name |
    Select-Object Name, Count |
    Format-Table -AutoSize
```

Observed: `Products loaded: 32951`; `pc_gamer`: **3** products; `portateis_cozinha_e_preparadores_de_alimentos`: **10** products. Thus **13** products are associated with **2** missing translation categories. These category names were originally identified by comparing the source Products and Translation CSV values; the script above counts their impacted products.

**Decision at M1:** Keep original Portuguese categories and flag missing English translations in Silver.

## C. Delivery dates by status (PowerShell)

```powershell
$orders = Import-Csv .\data\raw\olist\olist_orders_dataset.csv
$orders |
    Group-Object order_status |
    ForEach-Object {
        [PSCustomObject]@{
            Status = $_.Name
            Orders = $_.Count
            MissingDeliveryDate = @(
                $_.Group | Where-Object { -not $_.order_delivered_customer_date }
            ).Count
        }
    } |
    Format-Table -AutoSize
```

| Status | Orders | Missing delivery dates |
| --- | ---: | ---: |
| delivered | 96,478 | 8 |
| invoiced | 314 | 314 |
| shipped | 1,107 | 1,107 |
| processing | 301 | 301 |
| unavailable | 609 | 609 |
| canceled | 625 | 619 |
| created | 5 | 5 |
| approved | 2 | 2 |
| **Total** | **99,441** | **2,965** |

**Observed exceptions:** 8 delivered orders had no delivered-customer date; 6 canceled orders had a non-empty delivered-customer date. A blank delivery date on an undelivered order should not automatically be classed as invalid.

## D. Repeated review IDs (Docker/Pandas)

An earlier PowerShell attempt used an unset variable and produced invalid counts. Only the completed Pandas calculation below is used as evidence.

```powershell
docker compose run --rm pipeline python -c "import pandas as pd; df = pd.read_csv('/app/data/raw/olist/olist_order_reviews_dataset.csv', dtype=str); g = df.groupby('review_id')['order_id'].agg(['size', 'nunique']); dup = g[g['size'] > 1]; print('Reviews loaded:', len(df)); print('Duplicated review IDs:', len(dup)); print('Extra duplicate-key rows:', int((dup['size'] - 1).sum())); print('Review IDs linked to multiple orders:', int((dup['nunique'] > 1).sum())); print(dup.head(10).to_string())"
```

Observed output (summary):

```text
Reviews loaded: 99224
Duplicated review IDs: 789
Extra duplicate-key rows: 814
Review IDs linked to multiple orders: 789
```

**Interpretation:** Every repeated `review_id` in this source snapshot appeared against more than one distinct `order_id`. Do not deduplicate on `review_id` alone.

## E. Review composite keys (Docker/Pandas)

```powershell
docker compose run --rm pipeline python -c "import pandas as pd; df = pd.read_csv('/app/data/raw/olist/olist_order_reviews_dataset.csv', dtype=str); print('Total review rows:', len(df)); print('Duplicate (review_id, order_id) rows:', int(df.duplicated(['review_id', 'order_id']).sum())); print('Exact duplicate rows:', int(df.duplicated().sum())); print('Orders with multiple review rows:', int((df.groupby('order_id').size() > 1).sum()))"
```

Observed output:

```text
Total review rows: 99224
Duplicate (review_id, order_id) rows: 0
Exact duplicate rows: 0
Orders with multiple review rows: 547
```

**Observed key:** (`review_id`, `order_id`) is unique, while each individual column is not guaranteed unique. Source review grain is a review/order association. In later Gold models, avoid order-level metric duplication when joining to reviews; define explicit review aggregation logic.

## F. M1 completion record

- [x] `docs/olist_profiling.md`, `docs/olist_data_dictionary.md`, script and ignore rules merged to `main` via [PR #1](https://github.com/CandyCheng-git/end-to-end-sales-analytics-pipeline/pull/1) on 2026-10-25 UTC.
- [x] The local Docker command compared all nine source CSV header lists with the data dictionary; all **52 names, in order**, matched (2026-10-26 AEST).
- [x] The local Docker Compose run after the merge completed: 11 synthetic rows ingested, 5 dbt models built, 17 dbt data tests passed (`PASS=22 WARN=0 ERROR=0`), and `data/processed/daily_sales.csv` exported.
- [x] GitHub Actions Python unit tests passed for the merge commit. **This workflow does not run real Olist profiling or the full dbt pipeline.**

Rerun these commands against the same snapshot when investigating differences; the profiler records file hashes. M2 and M3 added ingestion and model checks later. These outputs come from local execution, not a GitHub runner processing the original CSVs.
