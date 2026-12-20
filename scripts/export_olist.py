"""Fixed CSV contracts and read-back reconciliation for a private M5 release."""
from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import duckdb

try:
    from . import generate_olist_targets as targets
    from .check_olist_targets import rows
except ImportError:
    import generate_olist_targets as targets
    from check_olist_targets import rows

NULL = "\\N"
PERFORMANCE = {
    "month_start": "date", "category_key": "text",
    "observed_actual_gmv_brl": "brl", "actual_gmv_brl": "brl", "target_gmv_brl": "brl",
    "gap_brl": "brl", "achievement_ratio": "ratio", "shortfall_brl": "brl", "positive_offset_brl": "brl",
    "has_actual_row": "bool", "has_target": "bool", "comparison_eligible": "bool",
    "snapshot_month_available": "bool", "source_coverage_confirmed": "bool", "is_simulated": "bool",
    "target_identity_matches": "bool", "snapshot_id": "text", "target_version": "text"}
DATES = {"date_day": "date", "month_start": "date", "year_number": "int", "month_number": "int", "day_number": "int"}
CATEGORIES = {"category_key": "text", "product_category_name": "text",
              "product_category_name_english": "text", "category_mapping_status": "text"}
TOTALS = {"category_month_count": "int", "unavailable_target_count": "int",
          "headline_actual_gmv_brl": "brl", "target_gmv_brl": "brl", "matched_actual_gmv_brl": "brl",
          "matched_target_gmv_brl": "brl", "untargeted_gmv_brl": "brl", "untargeted_category_count": "int",
          "comparable_shortfall_brl": "brl", "comparable_positive_offset_brl": "brl",
          "gap_brl": "brl", "achievement_ratio": "ratio", "source_coverage_confirmed": "bool", "is_simulated": "bool"}
QUALITY = {"snapshot_id": "text", "target_version": "text", "label": "text", **TOTALS,
           "source_rows": "int", "orders": "int", "items": "int", "products_missing_category": "int",
           "products_unmapped_translation": "int", "delivered_orders_without_items": "int",
           "delivered_orders_missing_payments": "int", "delivered_orders_nonzero_payment_difference": "int",
           "delivered_payment_difference_brl": "brl", "delivered_absolute_payment_difference_brl": "brl"}
CONTRACTS = {"performance.csv": PERFORMANCE, "dates.csv": DATES,
             "categories.csv": CATEGORIES, "quality_summary.csv": QUALITY}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cell(value, kind):
    if value is None:
        return NULL
    if kind in {"brl", "ratio"}:
        number = Decimal(str(value))
        require(number.is_finite(), "Nonfinite export amount")
        scale = Decimal(".01") if kind == "brl" else Decimal(".000000000001")
        rounded = number.quantize(scale, rounding=ROUND_HALF_UP)
        require(kind != "brl" or number == rounded, "Export would lose BRL precision")
        return format(rounded, "f")
    if kind == "bool":
        require(type(value) is bool, "Export boolean has wrong type")
        return str(value).lower()
    if kind == "date":
        require(type(value) is date, "Export date has wrong type")
        return value.isoformat()
    if kind == "int":
        require(type(value) is int, "Export integer has wrong type")
        return str(value)
    require(isinstance(value, str) and value != NULL, "Invalid text or reserved NULL token")
    return value


def records(conn, query):
    result = conn.execute(query)
    return [dict(zip([d[0] for d in result.description], row)) for row in result.fetchall()]


def gold_records(conn, manifest):
    data = {
        "performance.csv": records(conn, "select * from analytics.mart_olist_monthly_category_performance order by month_start, category_key"),
        "dates.csv": records(conn, "select * from analytics.dim_olist_date order by date_day"),
        "categories.csv": records(conn, "select distinct category_key, product_category_name, product_category_name_english, category_mapping_status from analytics.dim_olist_products order by category_key"),
    }
    quality = records(conn, "select * from analytics.mart_olist_performance_totals")
    require(len(quality) == 1, "Expected one Gold totals row")
    quality[0].update(records(conn, """select
        (select sum(source_row_count) from bronze.olist_ingestion_audit) as source_rows,
        (select count(*) from analytics.fct_olist_orders) as orders,
        (select count(*) from analytics.fct_olist_order_items) as items,
        (select count(*) from analytics.dim_olist_products where category_mapping_status='missing_source_category') as products_missing_category,
        (select count(*) from analytics.dim_olist_products where category_mapping_status='unmapped_translation') as products_unmapped_translation,
        count(*) filter(where order_status='delivered' and not has_items) as delivered_orders_without_items,
        count(*) filter(where order_status='delivered' and not has_payments) as delivered_orders_missing_payments,
        count(*) filter(where order_status='delivered' and reconciliation_status='nonzero_difference') as delivered_orders_nonzero_payment_difference,
        coalesce(sum(difference_brl) filter(where order_status='delivered'),0) as delivered_payment_difference_brl,
        coalesce(sum(absolute_difference_brl) filter(where order_status='delivered'),0) as delivered_absolute_payment_difference_brl
        from analytics.audit_olist_order_reconciliation""")[0])
    quality[0].update(snapshot_id=manifest["snapshot_lock"]["snapshot_id"],
                      target_version=manifest["target_version"], label=manifest["label"])
    data["quality_summary.csv"] = quality
    return data


def serialized(data):
    return {name: [{field: cell(row[field], kind) for field, kind in contract.items()} for row in data[name]]
            for name, contract in CONTRACTS.items()}


def verify_exports(directory, db, manifest, independent):
    exported = {}
    for name, contract in CONTRACTS.items():
        with (directory / name).open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            require(reader.fieldnames == list(contract), f"Export header mismatch: {name}")
            exported[name] = list(reader)
    with duckdb.connect(str(db), read_only=True) as conn:
        expected = serialized(gold_records(conn, manifest))
    require(exported == expected, "Export read-back differs from Gold rows, keys, order or values")
    performance = exported["performance.csv"]
    keys = [(r["month_start"], r["category_key"]) for r in performance]
    require(len(keys) == len(set(keys)) == independent["performance_cells"], "Export performance keys differ")
    require({m for m, _ in keys} == set(manifest["snapshot_lock"]["evaluation_months"]), "Export evaluation boundary mismatch")
    for field, evidence_field, predicate in [
        ("actual_gmv_brl", "headline_actual_brl", lambda r: True),
        ("actual_gmv_brl", "matched_actual_brl", lambda r: r["comparison_eligible"] == "true"),
        ("actual_gmv_brl", "untargeted_gmv_brl", lambda r: r["has_target"] == "false"),
        ("target_gmv_brl", "target_brl", lambda r: True),
        ("gap_brl", "gap_brl", lambda r: True),
        ("shortfall_brl", "shortfall_brl", lambda r: True),
        ("positive_offset_brl", "positive_offset_brl", lambda r: True),
    ]:
        amount = sum((Decimal(r[field]) for r in performance if predicate(r) and r[field] != NULL), Decimal(0))
        require(amount == Decimal(independent[evidence_field]), f"CSV/independent total mismatch: {field}")
    category_keys = [r["category_key"] for r in exported["categories.csv"]]
    require(len(category_keys) == len(set(category_keys)) and {c for _, c in keys} <= set(category_keys), "Category lookup keys mismatch")
    days = [r["date_day"] for r in exported["dates.csv"]]
    require(len(days) == len(set(days)), "Date lookup duplicate key")
    day_set = set(days)
    for month in manifest["snapshot_lock"]["evaluation_months"]:
        day = date.fromisoformat(month)
        while day.strftime("%Y-%m-01") == month:
            require(day.isoformat() in day_set, "Date lookup misses evaluation day")
            day += timedelta(days=1)
    require(all(r["source_coverage_confirmed"] == "false" and r["is_simulated"] == "true"
                for r in performance + exported["quality_summary.csv"]), "Unsupported export scope claim")
    return exported


def trace_items(data_dir, db, manifest, exported):
    """Trace one deterministic source item per selected month with delivered activity."""
    orders = {r["order_id"]: r for r in rows(data_dir, "olist_orders_dataset.csv")}
    products = {r["product_id"]: r for r in rows(data_dir, "olist_products_dataset.csv")}
    selected, seen = [], set()
    lock = manifest["snapshot_lock"]
    performance = {(r["month_start"], r["category_key"]): r for r in exported["performance.csv"]}
    with duckdb.connect(str(db), read_only=True) as conn:
        for item in sorted(rows(data_dir, "olist_order_items_dataset.csv"), key=lambda r: (r["order_id"], int(r["order_item_id"]))):
            order = orders[item["order_id"]]
            month = order["order_purchase_timestamp"][:7] + "-01"
            if order["order_status"] != "delivered" or month not in lock["baseline_months"] + lock["evaluation_months"]:
                continue
            category = products[item["product_id"]]["product_category_name"].strip() or "__missing_category__"
            if month in seen:
                continue
            seen.add(month)
            price, freight = Decimal(item["price"]), Decimal(item["freight_value"])
            silver = conn.execute("select price, freight_value from analytics.stg_olist_order_items where order_id=? and order_item_id=?",
                                  [item["order_id"], int(item["order_item_id"])]).fetchall()
            require(silver == [(price, freight)], "Source/Silver item trace differs")
            gold = conn.execute("select item_gmv_brl, freight_brl, month_start, category_key from analytics.fct_olist_order_items where order_id=? and order_item_id=?",
                                [item["order_id"], int(item["order_item_id"])]).fetchall()
            require(gold == [(price, freight, date.fromisoformat(month), category)], "Source/Gold item trace differs")
            cell_row = performance.get((month, category))
            if month in lock["evaluation_months"]:
                require(cell_row is not None, "Traced item cell absent from export")
            selected.append({"order_id": item["order_id"], "order_item_id": item["order_item_id"],
                             "month_start": month, "category_key": category, "item_gmv_brl": f"{price:.2f}",
                             "freight_brl": f"{freight:.2f}", "performance_cell": cell_row,
                             "role": "evaluation" if cell_row else "baseline (not in performance export)"})
    require(bool(selected), "No traceable source items")
    return selected


def check_source_quality(data_dir, manifest, exported):
    """Calculate diagnostic counts and payment gaps from CSVs, without Gold SQL."""
    from collections import defaultdict
    orders = {r["order_id"]: r for r in rows(data_dir, "olist_orders_dataset.csv")}
    products = rows(data_dir, "olist_products_dataset.csv")
    translations = {r["product_category_name"].strip().lower(): r["product_category_name_english"].strip()
                    for r in rows(data_dir, "product_category_name_translation.csv")}
    items, payments = defaultdict(list), defaultdict(list)
    for item in rows(data_dir, "olist_order_items_dataset.csv"):
        items[item["order_id"]].append(Decimal(item["price"]) + Decimal(item["freight_value"]))
    for payment in rows(data_dir, "olist_order_payments_dataset.csv"):
        payments[payment["order_id"]].append(Decimal(payment["payment_value"]))
    delivered = [key for key, order in orders.items() if order["order_status"].strip() == "delivered"]
    differences = [sum(payments[key], Decimal(0)) - sum(items[key], Decimal(0)) for key in delivered if items[key] and payments[key]]
    expected = {"source_rows": sum(s["rows"] for s in manifest["snapshot_lock"]["source_files"].values()),
                "orders": len(orders), "items": sum(len(v) for v in items.values()),
                "products_missing_category": sum(not r["product_category_name"].strip() for r in products),
                "products_unmapped_translation": sum(bool(r["product_category_name"].strip()) and r["product_category_name"].strip().lower() not in translations for r in products),
                "delivered_orders_without_items": sum(not items[k] for k in delivered),
                "delivered_orders_missing_payments": sum(not payments[k] for k in delivered),
                "delivered_orders_nonzero_payment_difference": sum(v != 0 for v in differences),
                "delivered_payment_difference_brl": sum(differences, Decimal(0)),
                "delivered_absolute_payment_difference_brl": sum(map(abs, differences), Decimal(0))}
    quality = exported["quality_summary.csv"][0]
    for field, value in expected.items():
        require(quality[field] == cell(value, QUALITY[field]), f"Independent source/quality summary mismatch: {field}")
    category_rows = set()
    for product in products:
        category = product["product_category_name"].strip()
        english = translations.get(category.lower()) if category else None
        status = "missing_source_category" if not category else "unmapped_translation" if english is None else "translated"
        category_rows.add((category or "__missing_category__", category or NULL, english or NULL, status))
    require(category_rows == {tuple(row[f] for f in CATEGORIES) for row in exported["categories.csv"]},
            "Independent source/category lookup mismatch")


def export_checked(data_dir, db, bundle, directory, independent):
    manifest = targets.verify_bundle(bundle)
    require(independent["snapshot_id"] == manifest["snapshot_lock"]["snapshot_id"] and
            independent["target_version"] == manifest["target_version"], "Independent result identity differs")
    directory.mkdir()
    with duckdb.connect(str(db), read_only=True) as conn:
        data = serialized(gold_records(conn, manifest))
    for name, contract in CONTRACTS.items():
        targets.write_csv(directory / name, list(contract), data[name])
    exported = verify_exports(directory, db, manifest, independent)
    check_source_quality(data_dir, manifest, exported)
    traces = trace_items(data_dir, db, manifest, exported)
    (directory / "item_trace.json").write_text(json.dumps(traces, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"export_contract_version": "1", "snapshot_lock": manifest["snapshot_lock"],
            "target_version": manifest["target_version"], "label": manifest["label"],
            "limitations": manifest["limitations"], "source_coverage_confirmed": False,
            "independent_reconciliation": independent, "csv_contracts": CONTRACTS,
            "csv_encoding": "UTF-8", "csv_line_ending": "LF", "csv_null": NULL,
            "csv_ratio_scale": 12, "outputs": {name: {"sha256": targets.sha256_file(directory / name),
                "rows": len(data[name]) if name in data else len(traces)} for name in [*CONTRACTS, "item_trace.json"]}}
