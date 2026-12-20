"""Read-only independent Decimal reconciliation of M4 targets and performance."""
from __future__ import annotations

import argparse
import calendar
import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import duckdb

try:
    from .generate_olist_targets import verify_bundle, validate_inputs
except ImportError:
    from generate_olist_targets import verify_bundle, validate_inputs


def rows(directory, filename):
    with (directory / filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check_achievement(ratio, actual, target):
    if not target:
        assert ratio is None, "Achievement must be NULL without a positive target"
    else:
        assert ratio is not None and abs(Decimal(str(ratio))-actual/target) < Decimal("1e-12"), "Achievement differs from matched amounts"


def check(data_dir, db_path, bundle):
    manifest = verify_bundle(bundle)
    lock = manifest["snapshot_lock"]
    validate_inputs(data_dir, db_path, lock)
    orders = {r["order_id"]: r for r in rows(data_dir, "olist_orders_dataset.csv")}
    products = {r["product_id"]: r for r in rows(data_dir, "olist_products_dataset.csv")}
    actuals, baseline = defaultdict(Decimal), defaultdict(Decimal)
    items = rows(data_dir, "olist_order_items_dataset.csv")
    for item in items:
        order = orders[item["order_id"]]
        if order["order_status"] != "delivered":
            continue
        month = order["order_purchase_timestamp"][:7] + "-01"
        category = products[item["product_id"]]["product_category_name"] or "__missing_category__"
        value = Decimal(item["price"])
        actuals[month, category] += value
        if month in lock["baseline_months"]:
            baseline[category] += value
    targets = {(m, c): (v / Decimal(3) * Decimal("1.05")).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
               for m in lock["evaluation_months"] for c, v in baseline.items()}
    evaluation = {key: value for key, value in actuals.items() if key[0] in lock["evaluation_months"]}
    expected_keys = set(evaluation) | set(targets)
    with duckdb.connect(str(db_path), read_only=True) as conn:
        def records(query):
            result = conn.execute(query)
            names = [d[0] for d in result.description]
            return [dict(zip(names, r)) for r in result.fetchall()]

        gold_actuals = {(str(r["month_start"]), r["category_key"]): r["actual_gmv_brl"]
                        for r in records("select * from analytics.mart_olist_monthly_category_actuals")}
        assert gold_actuals == dict(actuals), "All-period raw CSV/Gold monthly amounts differ"
        loaded = {(str(r["month_start"]), r["category_key"]): r["target_gmv_brl"]
                  for r in records("select * from analytics.seed_olist_sales_targets")}
        assert loaded == targets, "Independent Decimal targets differ"
        performance = records("select * from analytics.mart_olist_monthly_category_performance")
        keys = [(str(r["month_start"]), r["category_key"]) for r in performance]
        assert len(keys) == len(set(keys)) and set(keys) == expected_keys, "Performance key union differs"
        for row, key in zip(performance, keys):
            actual, target = evaluation.get(key, Decimal(0)), targets.get(key)
            assert row["actual_gmv_brl"] == actual
            assert row["observed_actual_gmv_brl"] == evaluation.get(key)
            assert row["target_gmv_brl"] == target
            assert row["has_actual_row"] == (key in evaluation)
            assert row["has_target"] == (key in targets)
            assert row["comparison_eligible"] == (key in targets)
            assert row["snapshot_month_available"] and not row["source_coverage_confirmed"]
            assert row["target_version"] == manifest["target_version"] and row["snapshot_id"] == lock["snapshot_id"]
            gap = None if target is None else actual-target
            assert row["gap_brl"] == gap
            assert row["shortfall_brl"] == (None if gap is None else max(-gap, Decimal(0)))
            assert row["positive_offset_brl"] == (None if gap is None else max(gap, Decimal(0)))
            check_achievement(row["achievement_ratio"], actual, target)
        total = records("select * from analytics.mart_olist_performance_totals")[0]
        headline = sum(evaluation.values(), Decimal(0))
        target_total = sum(targets.values(), Decimal(0))
        matched = sum((evaluation.get(k, Decimal(0)) for k in targets), Decimal(0))
        shortfall = sum((max(v-evaluation.get(k, Decimal(0)), Decimal(0)) for k,v in targets.items()), Decimal(0))
        offsets = sum((max(evaluation.get(k, Decimal(0))-v, Decimal(0)) for k,v in targets.items()), Decimal(0))
        assert total["headline_actual_gmv_brl"] == headline
        assert total["target_gmv_brl"] == target_total
        assert total["matched_actual_gmv_brl"] == matched
        assert total["matched_target_gmv_brl"] == target_total
        assert total["untargeted_gmv_brl"] == headline-matched
        assert total["category_month_count"] == len(expected_keys) and total["unavailable_target_count"] == 0
        assert total["untargeted_category_count"] == len({c for m,c in set(evaluation)-set(targets)})
        assert total["gap_brl"] == matched-target_total == offsets-shortfall
        assert total["comparable_shortfall_brl"] == shortfall and total["comparable_positive_offset_brl"] == offsets
        check_achievement(total["achievement_ratio"], matched, target_total)
        assert not total["source_coverage_confirmed"] and total["is_simulated"]
        for month in lock["evaluation_months"]:
            first = date.fromisoformat(month)
            days = calendar.monthrange(first.year, first.month)[1]
            assert conn.execute("select count(*) from analytics.dim_olist_date where month_start=?", [first]).fetchone()[0] == days
        assert conn.execute("select count(*) from analytics.fct_olist_order_items").fetchone()[0] == len(items)
        assert conn.execute("select count(*) from analytics.fct_olist_orders").fetchone()[0] == len(orders)
    return {"snapshot_id": lock["snapshot_id"], "target_version": manifest["target_version"],
            "all_period_actual_cells": len(actuals), "target_cells": len(targets), "performance_cells": len(expected_keys),
            "headline_actual_brl": str(headline), "target_brl": str(target_total), "matched_actual_brl": str(matched),
            "untargeted_gmv_brl": str(headline-matched), "gap_brl": str(matched-target_total),
            "shortfall_brl": str(shortfall), "positive_offset_brl": str(offsets), "source_coverage_confirmed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--db-path", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.data_dir, args.db_path, args.bundle), indent=2))
