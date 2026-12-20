"""Validate a fixed Olist snapshot and create a local simulated-target bundle.

This does not certify upstream coverage. No warehouse or source file is changed.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import re
import shutil
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import mkdtemp

import duckdb

try:
    from .ingest_olist import SOURCE_SCHEMAS, inspect_csv, sha256_file
except ImportError:
    from ingest_olist import SOURCE_SCHEMAS, inspect_csv, sha256_file

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1"
METHOD = "baseline_3_month_mean_x_1.05_half_up"
TARGET_FIELDS = ["month_start", "category_key", "target_gmv_brl", "target_version",
                 "snapshot_id", "is_simulated", "baseline_start", "baseline_end",
                 "growth_factor", "method"]
MONTH_FIELDS = ["month_start", "period_role", "snapshot_id", "target_version",
                "snapshot_month_available", "source_coverage_confirmed"]
LIMITATIONS = ["Upstream month completeness is unverified.",
               "Extraction/status cutoffs and eventual delivery outcomes are unverified.",
               "Targets are a demonstration assumption, not a forecast or company budget."]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def validate_lock(lock):
    if (lock.get("comparison_scope") != "fixed_historical_snapshot"
            or lock.get("source_coverage_confirmed") is not False
            or lock.get("rule_version") != VERSION):
        raise ValueError("Unsupported scope, coverage claim or rule version")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", lock.get("snapshot_id", "")):
        raise ValueError("Invalid snapshot identity")
    months = []
    for role in ("baseline_months", "evaluation_months"):
        values = lock.get(role, [])
        if len(values) != 3:
            raise ValueError("Exactly three months are required per period")
        for value in values:
            if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-01", value):
                raise ValueError("Months must be ISO first-of-month dates")
            months.append(date.fromisoformat(value))
    ordinals = [m.year * 12 + m.month for m in months]
    if ordinals != list(range(ordinals[0], ordinals[0] + 6)):
        raise ValueError("Baseline and evaluation must be six consecutive months")
    files = lock.get("source_files", {})
    if set(files) != set(SOURCE_SCHEMAS):
        raise ValueError("The lock must identify all nine canonical sources")
    for spec in files.values():
        if (not re.fullmatch(r"[0-9a-f]{64}", spec.get("sha256", ""))
                or type(spec.get("rows")) is not int or spec["rows"] < 0
                or type(spec.get("bytes")) is not int or spec["bytes"] <= 0):
            raise ValueError("Invalid source fingerprint")
    return months


def read_rows(data_dir, filename):
    with (data_dir / filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def unique_rows(rows, fields):
    result = {}
    for row in rows:
        key = tuple(row[f].strip() for f in fields)
        if not all(key) or key in result:
            raise ValueError(f"Missing/duplicate key: {fields} {key}")
        result[key] = row
    return result


def cents(value):
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid required amount") from exc
    if not amount.is_finite() or amount < 0 or amount * 100 != (amount * 100).to_integral():
        raise ValueError("Required amounts must be nonnegative BRL cents")
    return int(amount * 100)


def csv_baseline(data_dir, lock):
    orders = unique_rows(read_rows(data_dir, "olist_orders_dataset.csv"), ["order_id"])
    products = unique_rows(read_rows(data_dir, "olist_products_dataset.csv"), ["product_id"])
    items = unique_rows(read_rows(data_dir, "olist_order_items_dataset.csv"), ["order_id", "order_item_id"])
    payments = unique_rows(read_rows(data_dir, "olist_order_payments_dataset.csv"), ["order_id", "payment_sequential"])
    months = {}
    for key, row in orders.items():
        stamp = datetime.fromisoformat(row["order_purchase_timestamp"])
        months[key] = stamp.strftime("%Y-%m-01")
    for row in products.values():
        if row["product_category_name"].strip() == "__missing_category__":
            raise ValueError("Reserved missing-category key collision")
    for row in payments.values():
        cents(row["payment_value"])
        if (row["order_id"].strip(),) not in orders:
            raise ValueError("Orphan payment")
    totals = defaultdict(int)
    for row in items.values():
        order_key, product_key = (row["order_id"].strip(),), (row["product_id"].strip(),)
        if order_key not in orders or product_key not in products:
            raise ValueError("Orphan item or missing product")
        if not row["order_item_id"].isdigit() or int(row["order_item_id"]) <= 0:
            raise ValueError("Invalid item identifier")
        price = cents(row["price"])
        cents(row["freight_value"])
        if orders[order_key]["order_status"].strip() == "delivered" and months[order_key] in lock["baseline_months"]:
            category = products[product_key]["product_category_name"].strip() or "__missing_category__"
            totals[months[order_key], category] += price
    if not totals:
        raise ValueError("No delivered baseline item categories")
    return dict(totals)


def validate_inputs(data_dir, db_path, lock):
    validate_lock(lock)
    for filename, (_, headers) in SOURCE_SCHEMAS.items():
        rows, size, digest = inspect_csv(data_dir / filename, headers)
        if lock["source_files"][filename] != {"rows": rows, "bytes": size, "sha256": digest}:
            raise ValueError(f"Snapshot fingerprint mismatch: {filename}")
    baseline = csv_baseline(data_dir, lock)
    with duckdb.connect(str(db_path), read_only=True) as conn:
        audit = conn.execute("""select source_file, source_sha256, source_bytes,
            source_row_count, bronze_row_count from bronze.olist_ingestion_audit
            where run_id = (select run_id from bronze.olist_ingestion_audit
                order by ingested_at_utc desc, run_id desc limit 1)""").fetchall()
        if len(audit) != 9 or len({r[0] for r in audit}) != 9:
            raise ValueError("Latest ingestion audit is incomplete")
        for filename, digest, size, rows, bronze_rows in audit:
            if filename not in SOURCE_SCHEMAS or lock["source_files"][filename] != {"rows": rows, "bytes": size, "sha256": digest} or rows != bronze_rows:
                raise ValueError("Loaded snapshot differs from the lock")
            table, _ = SOURCE_SCHEMAS[filename]
            for schema, relation in [("bronze", table), ("analytics", "stg_" + table)]:
                if conn.execute(f"select count(*) from {schema}.{relation}").fetchone()[0] != rows:
                    raise ValueError(f"Loaded row count differs: {relation}")
            # Audit receipts alone cannot detect manual edits to a loaded table.
            difference = conn.execute(f"""with locked_csv as (
                select * from read_csv(?, header=true, all_varchar=true,
                    ignore_errors=false, null_padding=false)) select count(*) from (
                (select * from locked_csv except all select * from bronze.{table})
                union all (select * from bronze.{table} except all select * from locked_csv))""",
                [str(data_dir / filename)]).fetchone()[0]
            if difference:
                raise ValueError(f"Loaded content differs: {table}")
        silver = conn.execute("""select cast(date_trunc('month', o.order_purchase_timestamp) as varchar),
            coalesce(nullif(trim(p.product_category_name), ''), '__missing_category__'),
            cast(sum(i.price) * 100 as hugeint)
            from analytics.stg_olist_order_items i
            join analytics.stg_olist_orders o using(order_id)
            join analytics.stg_olist_products p using(product_id)
            where o.order_status='delivered' and cast(date_trunc('month', o.order_purchase_timestamp) as date)
                between cast(? as date) and cast(? as date)
            group by 1,2""", [lock["baseline_months"][0], lock["baseline_months"][-1]]).fetchall()
        if {(m[:10], c): int(v) for m, c, v in silver} != baseline:
            raise ValueError("Independent baseline CSV/Silver reconciliation failed")
    if any(sha256_file(data_dir / name) != spec['sha256'] for name, spec in lock['source_files'].items()):
        raise ValueError("Source changed during validation")
    return baseline


def target_cents(total_cents):
    # 105 / (3 * 100), rounded half up to one cent, using integers only.
    return (total_cents * 105 + 150) // 300


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def generate(lock_path, data_dir, db_path, output_dir, command=None):
    output_dir = Path(output_dir).resolve()
    allowed = [ROOT / "data" / "ci", ROOT / "data" / "processed"]
    if not any(output_dir.is_relative_to(p.resolve()) and output_dir != p.resolve() for p in allowed):
        raise ValueError("Output must be a new bundle under data/ci/ or data/processed/")
    if output_dir.exists():
        raise ValueError("Output destination already exists")
    lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    baseline = validate_inputs(Path(data_dir), Path(db_path), lock)
    target_version = "snapshot-v1-" + hashlib.sha256(canonical(lock)).hexdigest()[:20]
    totals = defaultdict(int)
    for (_, category), value in baseline.items():
        totals[category] += value
    end = date.fromisoformat(lock["baseline_months"][-1])
    end = end.replace(day=calendar.monthrange(end.year, end.month)[1])
    targets = []
    for month in lock["evaluation_months"]:
        for category, value in sorted(totals.items()):
            targets.append(dict(zip(TARGET_FIELDS, [month, category,
                f"{Decimal(target_cents(value))/100:.2f}", target_version, lock["snapshot_id"],
                "true", lock["baseline_months"][0], end.isoformat(), "1.05", METHOD])))
    months = [dict(zip(MONTH_FIELDS, [month, role, lock["snapshot_id"], target_version, "true", "false"]))
              for role in ("baseline", "evaluation") for month in lock[role + "_months"]]
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(mkdtemp(prefix=".target-bundle-", dir=output_dir.parent))
    try:
        write_csv(temporary / "seed_olist_sales_targets.csv", TARGET_FIELDS, targets)
        write_csv(temporary / "seed_olist_snapshot_months.csv", MONTH_FIELDS, months)
        manifest = {"generator_version": VERSION, "generator_sha256": sha256_file(Path(__file__)),
                    "command": command or sys.argv, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                    "snapshot_lock": lock, "target_version": target_version, "limitations": LIMITATIONS,
                    "label": "Simulated targets — fixed historical snapshot",
                    "outputs": {p.name: {"sha256": sha256_file(p), "rows": len(targets) if "sales_targets" in p.name else 6}
                                for p in temporary.iterdir()}}
        (temporary / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        verify_bundle(temporary)
        temporary.rename(output_dir)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return manifest


def verify_bundle(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    validate_lock(manifest["snapshot_lock"])
    expected_version = "snapshot-v1-" + hashlib.sha256(canonical(manifest["snapshot_lock"])).hexdigest()[:20]
    if manifest["target_version"] != expected_version:
        raise ValueError("Bundle version does not identify its snapshot lock")
    expected = {"seed_olist_sales_targets.csv", "seed_olist_snapshot_months.csv"}
    if set(manifest["outputs"]) != expected:
        raise ValueError("Incomplete bundle")
    for filename, receipt in manifest["outputs"].items():
        path = directory / filename
        if sha256_file(path) != receipt["sha256"]:
            raise ValueError("Bundle checksum mismatch")
        rows = read_rows(directory, filename)
        if not rows or len(rows) != receipt["rows"] or any(r["target_version"] != manifest["target_version"] for r in rows):
            raise ValueError("Bundle row/version mismatch")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-lock", type=Path, default=ROOT / "config/olist_fixed_snapshot.json")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/raw/olist")
    parser.add_argument("--db-path", type=Path, default=ROOT / "data/warehouse/sales.duckdb")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--verify-bundle", type=Path)
    args = parser.parse_args()
    try:
        if args.verify_bundle:
            result = verify_bundle(args.verify_bundle)
        elif args.output_dir:
            result = generate(args.snapshot_lock, args.data_dir, args.db_path, args.output_dir)
        else:
            parser.error("--output-dir or --verify-bundle is required")
        print(json.dumps({"target_version": result["target_version"], "outputs": result["outputs"]}))
    except (ValueError, OSError, duckdb.Error) as exc:
        parser.exit(1, f"Target bundle rejected: {exc}\n")


if __name__ == "__main__":
    main()
