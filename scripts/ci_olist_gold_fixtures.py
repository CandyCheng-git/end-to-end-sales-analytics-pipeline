"""Isolated core Gold fixtures, independent amount checks and rejection cases.

Run seed, dbt build (stg_olist_*, int_olist_*, tag:olist_core), check, then reject.
Only data/ci/sales.duckdb is used. Official targets and coverage are out of scope.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
from collections import defaultdict
from datetime import date
from decimal import Decimal

import duckdb

try:
    from . import ci_olist_fixtures as silver
except ImportError:
    import ci_olist_fixtures as silver


def fixtures():
    data = copy.deepcopy(silver.FIXTURES)
    for key, status, purchased in [
        ("o4", "delivered", "2018-02-01 00:00:00"),
        ("o5", "delivered", "2018-02-28 23:59:59"),
        ("o6", "delivered", "2018-02-15 10:00:00"),
        ("o7", "canceled", "2018-03-01 00:00:00"),
        ("o8", "delivered", "2018-03-02 00:00:00"),
        ("o9", "delivered", "2018-03-03 00:00:00"),
    ]:
        data["olist_orders"].append(
            (key, "c1", status, purchased, "", "", "2018-04-01 00:00:00", "")
        )
    data["olist_products"].append(
        ("p4", "eletronicos", "10", "30", "1", "300", "15", "10", "5")
    )
    data["olist_order_items"] += [
        ("o4", "1", "p3", "s1", "", "4.20", "0.80"),
        ("o5", "1", "p2", "s1", "", "0.00", "1.00"),
        ("o9", "1", "p1", "s1", "", "2.33", "0.10"),
        ("o9", "2", "p4", "s1", "", "3.67", "0.20"),
    ]
    data["olist_order_payments"] += [
        ("o5", "1", "voucher", "1", "0.00"),
        ("o8", "1", "credit_card", "1", "7.00"),
        ("o9", "1", "credit_card", "3", "6.30"),
    ]
    return data


def seed():
    silver.FIXTURES = fixtures()
    silver.seed()


def check():
    data = fixtures()
    orders = {r[0]: r for r in data["olist_orders"]}
    products = {r[0]: r for r in data["olist_products"]}
    items, payments = defaultdict(list), defaultdict(list)
    monthly = defaultdict(lambda: [Decimal(0), Decimal(0), 0, set()])
    for row in data["olist_order_items"]:
        items[row[0]].append(row)
        order = orders[row[0]]
        if order[2] == "delivered":
            key = (date.fromisoformat(order[3][:7] + "-01"),
                   products[row[2]][1] or "__missing_category__")
            cell = monthly[key]
            cell[0] += Decimal(row[5])
            cell[1] += Decimal(row[6])
            cell[2] += 1
            cell[3].add(row[0])
    for row in data["olist_order_payments"]:
        payments[row[0]].append(row)
    eq = silver.expect_equal
    with duckdb.connect(str(silver.DB_PATH), read_only=True) as conn:
        eq(conn.execute("select count(*) from analytics.fct_olist_orders").fetchone()[0],
           len(orders), "order preservation")
        eq(conn.execute("select count(*) from analytics.fct_olist_order_items").fetchone()[0],
           len(data["olist_order_items"]), "item preservation")
        for key, order in orders.items():
            children, paid = items[key], payments[key]
            gmv = sum((Decimal(r[5]) for r in children), Decimal(0)) if children else None
            freight = sum((Decimal(r[6]) for r in children), Decimal(0)) if children else None
            amount = sum((Decimal(r[4]) for r in paid), Decimal(0)) if paid else None
            expected = (order[2], date.fromisoformat(order[3][:10]), len(children), len(paid),
                        bool(children), bool(paid), gmv, freight, amount)
            eq(conn.execute(
                "select order_status, purchase_date, item_count, payment_count, "
                "has_items, has_payments, item_gmv_brl, freight_brl, payment_brl "
                "from analytics.fct_olist_orders where order_id = ?", [key]).fetchone(),
               expected, f"{key} independent order amounts and presence")
            difference = amount - gmv - freight if children and paid else None
            status = ("missing_both" if not children and not paid else
                      "missing_items" if not children else "missing_payments" if not paid else
                      "balanced" if difference == 0 else "nonzero_difference")
            eq(conn.execute(
                "select difference_brl, reconciliation_status, is_orphan "
                "from analytics.audit_olist_order_reconciliation where order_id = ?",
                [key]).fetchone(), (difference, status, False), f"{key} audit")
        eq(conn.execute("select count(*) from analytics.audit_olist_order_reconciliation").fetchone()[0],
           len(orders), "audit union count")
        eq(conn.execute("select * from analytics.mart_olist_monthly_category_actuals "
                        "order by month_start, category_key").fetchall(),
           sorted((month, cat, g, f, n, len(ids)) for (month, cat), (g, f, n, ids) in monthly.items()),
           "every month/category independently summed from source tuples")
        eq(conn.execute("select count(*), count(*) filter (where not has_items) "
                        "from analytics.fct_olist_orders where order_status='delivered'").fetchone(),
           (6, 2), "delivered denominator retains orders without items")
        eq(conn.execute("select item_gmv_brl / item_count from analytics.fct_olist_orders "
                        "where order_id='o1'").fetchone()[0], 8.5, "two items without payment fanout")
        eq(conn.execute("select item_gmv_brl from analytics.fct_olist_orders where order_id='o1'")
           .fetchone()[0], Decimal('17'), "o1 order AOV is 17, not average item price")
        dates = [date.fromisoformat(r[3][:10]) for r in orders.values()]
        eq(conn.execute("select min(date_day), max(date_day), count(*) from analytics.dim_olist_date")
           .fetchone(), (min(dates), max(dates), (max(dates) - min(dates)).days + 1),
           "contiguous source calendar")
        eq(conn.execute("select category_key, category_mapping_status from analytics.dim_olist_products "
                        "where product_id='p3'").fetchone(),
           ("__missing_category__", "missing_source_category"), "missing category retained")
        eq(conn.execute("select category_key, category_mapping_status from analytics.dim_olist_products "
                        "where product_id='p2'").fetchone(),
           ("pc_gamer", "unmapped_translation"), "untranslated category retained")
    print("All core Gold fixture assertions passed; no targets or coverage certified.")


def reject():
    # Mutate Bronze behind the staging views, test, and restore even on failure.
    cases = [
        ("olist_order_items", "price", "", "order_id='o1' and order_item_id='1'"),
        ("olist_order_items", "price", "-1", "order_id='o1' and order_item_id='1'"),
        ("olist_order_items", "freight_value", "bad", "order_id='o1' and order_item_id='1'"),
        ("olist_order_items", "product_id", "", "order_id='o1' and order_item_id='1'"),
        ("olist_order_payments", "payment_value", "-1", "order_id='o1' and payment_sequential='1'"),
        ("olist_orders", "order_purchase_timestamp", "bad", "order_id='o1'"),
        ("olist_products", "product_category_name", "__missing_category__", "product_id='p1'"),
        ("olist_order_items", "order_id", "orphan", "order_id='o1' and order_item_id='1'"),
    ]
    for table, column, invalid, predicate in cases:
        with duckdb.connect(str(silver.DB_PATH)) as conn:
            original = conn.execute(f"select * from bronze.{table}").fetchall()
            conn.execute(f"update bronze.{table} set {column} = ? where {predicate}", [invalid])
        selector = (
            "relationships_stg_olist_order_items_order_id__order_id__ref_stg_olist_orders_"
            if invalid == "orphan" else "olist_core_source_quality"
        )
        try:
            result = subprocess.run(
                ["dbt", "test", "--project-dir", "dbt", "--profiles-dir", ".",
                 "--indirect-selection", "cautious", "--select", selector],
                cwd=silver.ROOT, env={**os.environ, "DBT_DUCKDB_PATH": "data/ci/sales.duckdb"},
                capture_output=True, text=True,
            )
            artifact = json.loads((silver.ROOT / "dbt/target/run_results.json").read_text())
            failures = [r for r in artifact["results"] if r["status"] == "fail"]
            if result.returncode != 1 or not failures or any(r['status'] == 'error' for r in artifact['results']):
                raise AssertionError(f"Unexpected rejection outcome for {table}.{column}:\n{result.stdout}\n{result.stderr}")
            if invalid == "orphan" and not any("relationships" in r["unique_id"] for r in failures):
                raise AssertionError("Silver parent relationship must reject orphans")
            print(f"PASS deliberate rejection: {table}.{column}={invalid!r}")
        finally:
            with duckdb.connect(str(silver.DB_PATH)) as conn:
                conn.execute(f"delete from bronze.{table}")
                placeholders = ','.join('?' for _ in original[0])
                conn.executemany(f"insert into bronze.{table} values ({placeholders})", original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seed", "check", "reject"))
    {"seed": seed, "check": check, "reject": reject}[parser.parse_args().action]()
