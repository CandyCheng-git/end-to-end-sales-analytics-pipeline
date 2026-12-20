"""Target contract tests with synthetic CSVs, isolated databases and real receipts."""
import json
from decimal import Decimal

import duckdb
import pytest

from scripts import generate_olist_targets as targets
from scripts.ci_olist_target_fixtures import seed
from scripts.ingest_olist import ingest_olist
from scripts.check_olist_targets import check_achievement


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(targets, "ROOT", tmp_path)
    source = tmp_path / "source"
    db = tmp_path / "sales.duckdb"
    seed(source, db)
    with duckdb.connect(str(db)) as conn:
        conn.execute("create schema analytics")
        for table, _ in targets.SOURCE_SCHEMAS.values():
            conn.execute(f"create view analytics.stg_{table} as select * from bronze.{table}")
        conn.execute("""create or replace view analytics.stg_olist_orders as select * replace
            (cast(order_purchase_timestamp as timestamp) as order_purchase_timestamp) from bronze.olist_orders""")
        conn.execute("""create or replace view analytics.stg_olist_order_items as select * replace
            (cast(price as decimal(18,2)) as price) from bronze.olist_order_items""")
    lock = source / "snapshot-lock.json"
    destination = tmp_path / "data/processed/targets"
    return lock, source, db, destination


def test_amounts_repeatability_no_overwrite_and_manifest_integrity(inputs):
    lock, source, db, output = inputs
    before = targets.sha256_file(db)
    first = targets.generate(*inputs)
    second_output = output.with_name("rerun")
    second = targets.generate(lock, source, db, second_output)
    assert first["target_version"] == second["target_version"]
    for name in first["outputs"]:
        assert (output / name).read_bytes() == (second_output / name).read_bytes()
    rows = targets.read_rows(output, "seed_olist_sales_targets.csv")
    # Jan 10 + March 6, absent Feb contributes zero; denominator stays three.
    assert {r["target_gmv_brl"] for r in rows if r["category_key"] == "eletronicos"} == {"5.60"}
    assert len(rows) == 9
    assert targets.sha256_file(db) == before
    with pytest.raises(ValueError, match="already exists"):
        targets.generate(*inputs)
    (output / "seed_olist_sales_targets.csv").write_text("tampered")
    with pytest.raises(ValueError, match="checksum"):
        targets.verify_bundle(output)


@pytest.mark.parametrize("amount,expected", [(0,0),(1,0),(10,4),(30,11),(100,35),(105,37)])
def test_rounding_uses_half_up_cents(amount, expected):
    assert targets.target_cents(amount) == expected


@pytest.mark.parametrize("value", ["", "-0.01", "NaN", "Infinity", "1.001"])
def test_invalid_required_amounts(value):
    with pytest.raises(ValueError):
        targets.cents(value)


@pytest.mark.parametrize("ratio,actual,target,valid", [
    (None, "5", "0", True),
    (None, "0", "0", True),
    (0, "5", "0", False),
    (1.25, "5", "4", True),
    (1, "5", "4", False),
    (None, "5", "4", False),
])
def test_checker_achievement_handles_zero_and_rejects_wrong_ratios(ratio, actual, target, valid):
    if valid:
        check_achievement(ratio, Decimal(actual), Decimal(target))
    else:
        with pytest.raises(AssertionError):
            check_achievement(ratio, Decimal(actual), Decimal(target))


@pytest.mark.parametrize("change", ["coverage", "period", "missing_file", "source", "loaded", "silver", "audit"])
def test_rejections_leave_no_partial_bundle(inputs, change):
    lock_path, source, db, output = inputs
    lock = json.loads(lock_path.read_text())
    if change == "coverage":
        lock["source_coverage_confirmed"] = True
    elif change == "period":
        lock["evaluation_months"][0] = "2018-05-01"
    elif change == "missing_file":
        lock["source_files"].pop(next(iter(lock["source_files"])))
    elif change == "source":
        with (source / "olist_orders_dataset.csv").open("a") as stream:
            stream.write("broken")
    else:
        with duckdb.connect(str(db)) as conn:
            if change == "loaded":
                conn.execute("update bronze.olist_order_items set price='99.00' where order_id='o1'")
            elif change == "silver":
                conn.execute("create or replace view analytics.stg_olist_order_items as select * replace(cast(0 as decimal(18,2)) as price) from bronze.olist_order_items")
            else:
                conn.execute("delete from bronze.olist_ingestion_audit where source_file='olist_products_dataset.csv'")
    lock_path.write_text(json.dumps(lock))
    with pytest.raises((ValueError, duckdb.Error)):
        targets.generate(*inputs)
    assert not output.exists()
    assert not output.parent.exists() or not list(output.parent.glob(".target-bundle-*"))


def test_evaluation_amounts_do_not_set_targets(inputs):
    lock_path, source, db, output = inputs
    baseline_lock = json.loads(lock_path.read_text())
    baseline = targets.csv_baseline(source, baseline_lock)
    original = targets.generate(*inputs)
    original_rows = targets.read_rows(output, "seed_olist_sales_targets.csv")
    filename = source / "olist_order_items_dataset.csv"
    rows = targets.read_rows(source, filename.name)
    for row in rows:
        if row["order_id"] == "t1":
            row["price"] = "99999.00"
    targets.write_csv(filename, targets.SOURCE_SCHEMAS[filename.name][1], rows)
    assert targets.csv_baseline(source, baseline_lock) == baseline
    # A changed evaluation file still requires a revised lock, never a silent substitution.
    with pytest.raises(ValueError, match="fingerprint"):
        targets.generate(lock_path, source, db, output.with_name("stale-lock"))
    count, size, digest = targets.inspect_csv(filename, targets.SOURCE_SCHEMAS[filename.name][1])
    baseline_lock["source_files"][filename.name] = {"rows": count, "bytes": size, "sha256": digest}
    lock_path.write_text(json.dumps(baseline_lock))
    ingest_olist(source, db)
    revised_output = output.with_name("revised-snapshot")
    revised = targets.generate(lock_path, source, db, revised_output)
    revised_rows = targets.read_rows(revised_output, "seed_olist_sales_targets.csv")
    amounts = lambda data: [(r["month_start"], r["category_key"], r["target_gmv_brl"]) for r in data]
    assert amounts(revised_rows) == amounts(original_rows)
    assert original["target_version"] != revised["target_version"]


def test_partial_write_is_cleaned_up(inputs, monkeypatch):
    original = targets.write_csv
    calls = []
    def fail_second_write(*args):
        calls.append(args[0])
        if len(calls) == 2:
            raise OSError("injected write failure")
        return original(*args)
    monkeypatch.setattr(targets, "write_csv", fail_second_write)
    with pytest.raises(OSError, match="injected"):
        targets.generate(*inputs)
    output = inputs[-1]
    assert not output.exists() and not list(output.parent.glob(".target-bundle-*"))


def test_generated_bundle_cannot_be_written_into_source_or_repository_code(inputs):
    lock, source, db, _ = inputs
    with pytest.raises(ValueError, match="Output must"):
        targets.generate(lock, source, db, source / "targets")


@pytest.mark.parametrize("case", ["duplicate", "null_price", "orphan", "category_collision", "bad_date"])
def test_invalid_csv_content_is_rejected(inputs, case):
    lock_path, source, _, _ = inputs
    lock = json.loads(lock_path.read_text())
    name = "olist_order_items_dataset.csv"
    if case == "category_collision":
        name = "olist_products_dataset.csv"
    elif case == "bad_date":
        name = "olist_orders_dataset.csv"
    rows = targets.read_rows(source, name)
    if case == "duplicate": rows.append(rows[0])
    elif case == "null_price": rows[0]["price"] = ""
    elif case == "orphan": rows[0]["product_id"] = "absent"
    elif case == "category_collision": rows[0]["product_category_name"] = "__missing_category__"
    else: rows[0]["order_purchase_timestamp"] = "not-a-date"
    targets.write_csv(source / name, targets.SOURCE_SCHEMAS[name][1], rows)
    with pytest.raises(ValueError):
        targets.csv_baseline(source, lock)
