"""Read-only Olist target sensitivity, independently reconciled to original CSVs.

Run `python scripts/analyze_olist_sensitivity.py --help` from the repository root.
All output is exploratory: coverage notes are assumptions, not certification.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
MISSING = "__MISSING_SOURCE_CATEGORY__"
UPLIFTS = (0, 5, 10)
SOURCES = (
    ("olist_orders", "olist_orders_dataset.csv", "stg_olist_orders", "order_id"),
    ("olist_order_items", "olist_order_items_dataset.csv", "stg_olist_order_items", "order_item_key"),
    ("olist_products", "olist_products_dataset.csv", "stg_olist_products", "product_id"),
    ("olist_category_name_translation", "product_category_name_translation.csv", "stg_olist_category_name_translation", "product_category_name"),
)
MONTHLY_SQL = f"""select strftime(o.order_purchase_timestamp, '%Y-%m') as month_key,
    coalesce(p.product_category_name, '{MISSING}') as category_key,
    sum(cast(i.price * 100 as bigint))::bigint as cents
from analytics.stg_olist_order_items i
join analytics.stg_olist_orders o using(order_id)
join analytics.int_olist_products_enriched p using(product_id)
where o.order_status = 'delivered'
group by 1, 2 order by 1, 2"""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def periods(start: str) -> tuple[list[str], list[str]]:
    """Three preceding baseline months, followed by three evaluation months."""
    try:
        parsed = datetime.strptime(start, "%Y-%m")
        require(parsed.strftime("%Y-%m") == start, "Use YYYY-MM for evaluation start")
        index = parsed.year * 12 + parsed.month - 1
        months = [date((index + n) // 12, (index + n) % 12 + 1, 1).strftime("%Y-%m")
                  for n in range(-3, 3)]
    except (ValueError, OverflowError) as exc:
        raise ValueError("Evaluation start must be YYYY-MM with six valid months") from exc
    return months[:3], months[3:]


def monthly_target(baseline_cents: int, uplift_pct: int) -> int:
    """Exact ROUND_HALF_UP(baseline sum / 3 * (1 + uplift), 2) in cents."""
    require(baseline_cents >= 0 and uplift_pct >= 0, "Negative baseline or uplift")
    return (baseline_cents * (100 + uplift_pct) + 150) // 300


def money(cents: int) -> str:
    return f"{Decimal(cents) / 100:.2f}"


def achievement(actual: int, target: int) -> str | None:
    return f"{Decimal(actual) / target * 100:.6f}" if target else None


def calculate(actual: dict, baseline: list[str], evaluation: list[str], labels: dict) -> dict:
    """Rank sums of monthly shortfalls; retain period-net shortfall separately."""
    require(all(isinstance(v, int) and v >= 0 for v in actual.values()), "Invalid actual cents")
    categories = sorted({c for m, c in actual if m in baseline})
    require(bool(categories), "No baseline delivered categories")
    new = sorted({c for m, c in actual if m in evaluation} - set(categories))
    rows, summaries = [], []
    for scope in [*evaluation, "ALL"]:
        months = evaluation if scope == "ALL" else [scope]
        for uplift in UPLIFTS:
            group = []
            for category in categories:
                base = sum(actual.get((m, category), 0) for m in baseline)
                t = monthly_target(base, uplift)
                values = [actual.get((m, category), 0) for m in months]
                a, target = sum(values), t * len(months)
                group.append(dict(
                    scope=scope, uplift_pct=uplift, category_key=category,
                    category_label=labels.get(category, category),
                    baseline_total_cents=base, actual_cents=a, target_cents=target,
                    gap_cents=a-target,
                    shortfall_cents=sum(max(t-v, 0) for v in values),
                    positive_offset_cents=sum(max(v-t, 0) for v in values),
                    period_net_shortfall_cents=max(target-a, 0),
                    achievement_pct=achievement(a, target), rank=None,
                ))
            group.sort(key=lambda r: (-r["shortfall_cents"], r["category_key"]))
            prior, rank = None, None
            for position, row in enumerate(group, 1):
                if row["shortfall_cents"] > 0:
                    if row["shortfall_cents"] != prior:
                        rank = position
                    row["rank"], prior = rank, row["shortfall_cents"]
            a = sum(r["actual_cents"] for r in group)
            target = sum(r["target_cents"] for r in group)
            sf = sum(r["shortfall_cents"] for r in group)
            offset = sum(r["positive_offset_cents"] for r in group)
            headline = sum(v for (m, _), v in actual.items() if m in months)
            new_actual = sum(actual.get((m, c), 0) for m in months for c in new)
            require(target-sf+offset == a, "Scenario bridge failed")
            require(a+new_actual == headline, "Actual-only reconciliation failed")
            summaries.append(dict(
                scope=scope, uplift_pct=uplift, matched_actual_brl=money(a),
                target_brl=money(target), gap_brl=money(a-target),
                achievement_pct=achievement(a, target), shortfall_brl=money(sf),
                positive_offset_brl=money(offset),
                period_net_shortfall_brl=money(sum(r["period_net_shortfall_cents"] for r in group)),
                shortfall_categories=sum(r["shortfall_cents"] > 0 for r in group),
                target_categories=len(categories), actual_only_gmv_brl=money(new_actual),
                headline_actual_brl=money(headline),
            ))
            rows.extend(group)
    comparisons, movements = [], []
    for scope in [*evaluation, "ALL"]:
        for lo, hi in [(0, 5), (5, 10), (0, 10)]:
            low = {r["category_key"]: r for r in rows if r["scope"] == scope and r["uplift_pct"] == lo}
            high = {r["category_key"]: r for r in rows if r["scope"] == scope and r["uplift_pct"] == hi}
            common = [c for c in categories if low[c]["rank"] and high[c]["rank"]]
            distances = [abs(low[c]["rank"]-high[c]["rank"]) for c in common]
            require(all(high[c]["shortfall_cents"] >= low[c]["shortfall_cents"] for c in categories),
                    "Shortfall must not decrease when uplift increases")
            comparison = dict(
                scope=scope, from_pct=lo, to_pct=hi,
                common_shortfall_categories=len(common),
                rank_changed_categories=sum(d > 0 for d in distances),
                max_rank_movement=max(distances, default=0),
                mean_absolute_rank_movement=sum(distances)/len(distances) if distances else None,
                new_shortfall_categories=[c for c in categories if not low[c]["rank"] and high[c]["rank"]],
            )
            for k in (3, 10):
                left = {c for c in categories if low[c]["rank"] and low[c]["rank"] <= k}
                right = {c for c in categories if high[c]["rank"] and high[c]["rank"] <= k}
                comparison.update({f"top{k}_overlap": len(left & right),
                                   f"top{k}_from_count": len(left), f"top{k}_to_count": len(right)})
            comparisons.append(comparison)
            for c in categories:
                if low[c]["rank"] != high[c]["rank"]:
                    movements.append(dict(scope=scope, from_pct=lo, to_pct=hi, category_key=c,
                                          rank_from=low[c]["rank"], rank_to=high[c]["rank"],
                                          shortfall_from_brl=money(low[c]["shortfall_cents"]),
                                          shortfall_to_brl=money(high[c]["shortfall_cents"])))
    return dict(categories=rows, summary=summaries, comparisons=comparisons, movements=movements,
                actual_only=[dict(month=m, category_key=c, actual_brl=money(actual.get((m, c), 0)),
                                  has_target=False) for m in evaluation for c in new])


def read_csv(path: Path, required: set[str]) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames is not None and required <= set(reader.fieldnames),
                f"Missing required headers: {path.name}")
        require(len(reader.fieldnames) == len(set(reader.fieldnames)), f"Duplicate headers: {path.name}")
        rows = []
        for row in reader:
            require(None not in row and all(v is not None for v in row.values()),
                    f"Malformed CSV row: {path.name}")
            rows.append({k: v.strip() for k, v in row.items()})
        return rows


def unique(rows: list[dict], keys: tuple[str, ...], name: str) -> dict:
    result = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        require(all(key) and key not in result, f"Null or duplicate {name} key")
        result[key] = row
    return result


def csv_actuals(raw_dir: Path) -> tuple[dict, dict, list[dict], list[int]]:
    orders = read_csv(raw_dir/SOURCES[0][1], {"order_id", "order_status", "order_purchase_timestamp"})
    items = read_csv(raw_dir/SOURCES[1][1], {"order_id", "order_item_id", "product_id", "price"})
    products = read_csv(raw_dir/SOURCES[2][1], {"product_id", "product_category_name"})
    translations = read_csv(raw_dir/SOURCES[3][1], {"product_category_name", "product_category_name_english"})
    order_map = unique(orders, ("order_id",), "CSV order")
    product_map = unique(products, ("product_id",), "CSV product")
    unique(items, ("order_id", "order_item_id"), "CSV item")
    unique(translations, ("product_category_name",), "CSV translation")
    require(all(p["product_category_name"] != MISSING for p in products), "Reserved category collision")
    labels = {r["product_category_name"].lower(): r["product_category_name_english"] for r in translations}
    labels = {r["product_category_name"]: labels.get(r["product_category_name"].lower(), r["product_category_name"])
              for r in products if r["product_category_name"]}
    labels[MISSING] = "Missing source category (quality bucket)"
    for order in orders:
        timestamp = datetime.fromisoformat(order["order_purchase_timestamp"])
        require(timestamp.tzinfo is None, "Expected source-local purchase timestamp without timezone")
        order["purchase_date"] = timestamp.date().isoformat()
    actual = defaultdict(int)
    for item in items:
        require((item["order_id"],) in order_map and (item["product_id"],) in product_map,
                "CSV item missing order or product")
        price = Decimal(item["price"])
        require(price.is_finite() and price >= 0 and price*100 == (price*100).to_integral_value(),
                "Invalid item price; expected nonnegative exact cents")
        order = order_map[item["order_id"],]
        if order["order_status"].lower() == "delivered":
            category = product_map[item["product_id"],]["product_category_name"] or MISSING
            actual[order["purchase_date"][:7], category] += int(price*100)
    coverage = []
    for month in sorted({o["purchase_date"][:7] for o in orders}):
        group = [o for o in orders if o["purchase_date"].startswith(month)]
        daily = Counter(o["purchase_date"] for o in group)
        delivered = [o for o in group if o["order_status"].lower() == "delivered"]
        coverage.append(dict(month=month, orders=len(group), active_days=len(daily),
                             calendar_days=calendar.monthrange(*map(int, month.split("-")))[1],
                             first_purchase=min(daily), last_purchase=max(daily),
                             delivered_orders=len(delivered),
                             last_delivered_purchase=max((o["purchase_date"] for o in delivered), default=None)))
    return dict(actual), labels, coverage, list(map(len, (orders, items, products, translations)))


def warehouse_actuals(con, raw_dir: Path) -> tuple[dict, list[dict]]:
    con.execute("set TimeZone='UTC'")
    sources = []
    for table, filename, silver, key in SOURCES:
        path = raw_dir/filename
        audit = con.execute("""select source_sha256, source_bytes, source_row_count,
            bronze_row_count, cast(ingested_at_utc as varchar), run_id
            from bronze.olist_ingestion_audit where target_table=?
            order by ingested_at_utc desc, run_id desc limit 1""", ["bronze."+table]).fetchone()
        require(audit is not None, f"Missing ingestion audit: {table}")
        counts = [con.execute(f"select count(*) from {t}").fetchone()[0]
                  for t in ("bronze."+table, "analytics."+silver)]
        require(sha256(path) == audit[0] and path.stat().st_size == audit[1], f"Source hash/bytes mismatch: {filename}")
        require(counts[0] == counts[1] == audit[2] == audit[3], f"Audited row count mismatch: {table}")
        n, distinct = con.execute(f"select count(*), count(distinct {key}) from analytics.{silver}").fetchone()
        require(n == distinct, f"Null or duplicate Silver key: {silver}")
        sources.append(dict(file=filename, sha256=audit[0], bytes=audit[1], rows=n,
                            audit_utc=audit[4], run_id=audit[5]))
    n = sources[1]["rows"]
    require(con.execute("select count(*)=count(distinct product_id) from analytics.int_olist_products_enriched").fetchone()[0],
            "Duplicate/null enriched product key")
    joined = con.execute("""select count(*), count(distinct i.order_item_key),
        count(*) filter(where o.order_id is null or p.product_id is null or i.price is null
                        or i.price < 0 or o.order_purchase_timestamp is null)
        from analytics.stg_olist_order_items i
        left join analytics.stg_olist_orders o using(order_id)
        left join analytics.int_olist_products_enriched p using(product_id)""").fetchone()
    require(joined == (n, n, 0), "Item join fanout, missing parent, date or invalid price")
    return {(m, c): int(v) for m, c, v in con.execute(MONTHLY_SQL).fetchall()}, sources


def verify_scenarios(con, result: dict, baseline: list[str], evaluation: list[str]) -> None:
    """Independent SQL rounding and month/category shortfall aggregation."""
    for uplift in UPLIFTS:
        query = f"""with monthly as ({MONTHLY_SQL}),
            b as (select category_key, sum(cents)::bigint cents from monthly
                  where month_key in (?, ?, ?) group by 1),
            e as (select * from (values (?), (?), (?)) v(month_key)),
            cells as (select b.category_key, ((b.cents * {100+uplift} + 150) // 300) t,
                      coalesce(a.cents,0) actual
                      from b cross join e left join monthly a
                      on a.category_key=b.category_key and a.month_key=e.month_key)
            select category_key, sum(t)::bigint, sum(actual)::bigint,
                   sum(greatest(t-actual,0))::bigint from cells group by 1 order by 1"""
        observed = con.execute(query, baseline+evaluation).fetchall()
        expected = sorted((r["category_key"], r["target_cents"], r["actual_cents"], r["shortfall_cents"])
                          for r in result["categories"] if r["scope"] == "ALL" and r["uplift_pct"] == uplift)
        require(observed == expected, f"Independent SQL scenario verification failed: {uplift}%")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(warehouse: Path, raw_dir: Path, output_dir: Path, evaluation_start: str, coverage_note: str) -> dict:
    baseline, evaluation = periods(evaluation_start)
    require(bool(coverage_note.strip()), "Coverage note is required; activity does not certify completeness")
    warehouse, raw_dir, output_dir = (p.resolve() for p in (warehouse, raw_dir, output_dir))
    require(warehouse.is_file(), "Warehouse does not exist; build Olist Silver first")
    require(not output_dir.exists(), "Output already exists; choose a new run directory")
    require(not output_dir.is_relative_to(raw_dir) and not raw_dir.is_relative_to(output_dir),
            "Output must be separate from source CSV directory")
    require(not warehouse.is_relative_to(output_dir), "Output must be separate from warehouse")
    before = sha256(warehouse)
    with duckdb.connect(str(warehouse), read_only=True) as con:
        actual, sources = warehouse_actuals(con, raw_dir)
        independent, labels, coverage, parsed_counts = csv_actuals(raw_dir)
        require(actual == independent, "Original CSV and Silver month/category cents differ")
        require(parsed_counts == [s["rows"] for s in sources], "Parsed CSV counts differ from audit")
        observed_months = {r["month"] for r in coverage}
        require(set(baseline+evaluation) <= observed_months, "Selected months missing from source; no automatic reselection")
        result = calculate(actual, baseline, evaluation, labels)
        verify_scenarios(con, result, baseline, evaluation)
    require(sha256(warehouse) == before, "Warehouse changed during read-only analysis")
    require(all(sha256(raw_dir/s["file"]) == s["sha256"] for s in sources), "Source changed during analysis")
    fingerprint = hashlib.sha256(json.dumps(dict(sources=sources, baseline=baseline,
        evaluation=evaluation, script=sha256(Path(__file__))), sort_keys=True).encode()).hexdigest()
    manifest = dict(
        observed_at_utc=datetime.now(timezone.utc).isoformat(),
        python_version=sys.version.split()[0], duckdb_version=duckdb.__version__,
        script_sha256=sha256(Path(__file__)), analysis_version=fingerprint,
        baseline_months=baseline, evaluation_months=evaluation,
        simulated_targets=True, uplift_pct=list(UPLIFTS),
        target_versions={str(g): f"simulated_{g}pct_{fingerprint[:12]}" for g in UPLIFTS},
        coverage_note=coverage_note, assessment="Share with caveats",
        coverage_caveat="Local snapshot reconciliation and daily activity do not certify source completeness or cohort finality.",
        shortfall_method="Sum max(monthly target - monthly actual, 0) across selected months; rank positive shortfalls only.",
        sources=sources, warehouse_sha256_before=before, warehouse_sha256_after=before,
        checks=["audited source hashes/bytes/counts", "Silver key and join grain", "independent original CSV monthly cents",
                "independent SQL scenario targets and shortfalls", "bridges and actual-only reconciliation",
                "shortfall monotonicity", "warehouse and sources unchanged"],
    )
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    # A failed run never leaves a new directory that looks like a successful run.
    with tempfile.TemporaryDirectory(prefix=".sensitivity-", dir=output_dir.parent) as temp:
        stage = Path(temp)/"complete"
        stage.mkdir()
        (stage/"results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        for key, filename, empty_fields in [
            ("categories", "category_scenarios.csv", []), ("summary", "scenario_summary.csv", []),
            ("movements", "rank_movements.csv", ["scope", "from_pct", "to_pct", "category_key", "rank_from", "rank_to", "shortfall_from_brl", "shortfall_to_brl"]),
            ("actual_only", "actual_only.csv", ["month", "category_key", "actual_brl", "has_target"]),
        ]:
            data = result[key]
            write_csv(stage/filename, data, list(data[0]) if data else empty_fields)
        write_csv(stage/"coverage.csv", coverage, list(coverage[0]))
        (stage/"monthly_actuals.sql").write_text(MONTHLY_SQL+"\n", encoding="utf-8")
        manifest["output_sha256"] = {p.name: sha256(p) for p in sorted(stage.iterdir())}
        (stage/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        os.rename(stage, output_dir)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", type=Path, default=ROOT/"data/warehouse/sales.duckdb")
    parser.add_argument("--raw-dir", type=Path, default=ROOT/"data/raw/olist")
    parser.add_argument("--output-dir", type=Path, default=ROOT/"data/processed/olist/sensitivity")
    parser.add_argument("--evaluation-start", required=True, help="YYYY-MM; three evaluation months, preceded by three baseline months")
    parser.add_argument("--coverage-note", required=True, help="Selection evidence and limitations; not proof of completeness")
    args = parser.parse_args(argv)
    try:
        run(args.warehouse, args.raw_dir, args.output_dir, args.evaluation_start, args.coverage_note)
    except (ValueError, OSError, InvalidOperation, duckdb.Error) as exc:
        print(f"Sensitivity analysis failed: {exc}", file=sys.stderr)
        return 1
    print(f"Sensitivity analysis complete (Share with caveats): {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
