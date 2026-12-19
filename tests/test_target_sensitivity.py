"""Sensitivity contract tests; every dataset is generated synthetic data."""

import csv
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from scripts import analyze_olist_sensitivity as analysis


def selected(result, category, uplift=0, scope="ALL"):
    return next(r for r in result["categories"] if r["category_key"] == category
                and r["uplift_pct"] == uplift and r["scope"] == scope)


def test_month_window_crosses_year_and_rejects_ambiguous_dates():
    assert analysis.periods("2020-01") == (
        ["2019-10", "2019-11", "2019-12"], ["2020-01", "2020-02", "2020-03"])
    for value in ("2020-1", "2020-13", "2020-01-01", "0001-01"):
        with pytest.raises(ValueError):
            analysis.periods(value)


def test_round_half_up_once_per_month_not_after_three_months():
    # BRL .30 / 3 * 1.05 = .105 -> .11; three monthly targets = .33.
    assert analysis.monthly_target(30, 5) == 11
    assert analysis.monthly_target(30, 5) * 3 == 33
    assert analysis.monthly_target(29, 5) == 10


def test_monthly_shortfalls_do_not_net_against_other_months():
    baseline, evaluation = analysis.periods("2020-04")
    actual = {(m, "a"): 10000 for m in baseline}
    actual.update({(m, "a"): value for m, value in zip(evaluation, [5000, 15000, 10000])})
    result = analysis.calculate(actual, baseline, evaluation, {})
    row = selected(result, "a")
    assert (row["gap_cents"], row["shortfall_cents"], row["positive_offset_cents"]) == (0, 5000, 5000)
    assert row["period_net_shortfall_cents"] == 0
    assert selected(result, "a", 5)["shortfall_cents"] == 6000


def test_target_only_actual_only_zero_target_and_new_shortfall():
    baseline, evaluation = analysis.periods("2020-04")
    actual = {(m, "a"): 10000 for m in baseline}
    actual.update({(m, "a"): 10500 for m in evaluation})
    actual[baseline[0], "target_only"] = 900
    actual[baseline[0], "zero"] = 0
    actual[evaluation[0], "zero"] = 100
    actual[evaluation[0], "new"] = 700
    result = analysis.calculate(actual, baseline, evaluation, {})
    assert selected(result, "target_only")["shortfall_cents"] == 900
    assert selected(result, "zero")["achievement_pct"] is None
    assert selected(result, "zero")["positive_offset_cents"] == 100
    assert all(r["category_key"] != "new" for r in result["categories"])
    assert selected(result, "a", 0)["rank"] is None
    assert selected(result, "a", 5)["rank"] is None
    assert selected(result, "a", 10)["shortfall_cents"] == 1500
    comparison = next(c for c in result["comparisons"] if c["scope"] == "ALL"
                      and c["from_pct"] == 5 and c["to_pct"] == 10)
    assert comparison["new_shortfall_categories"] == ["a"]
    summary = next(r for r in result["summary"] if r["scope"] == "ALL" and r["uplift_pct"] == 0)
    assert summary["actual_only_gmv_brl"] == "7.00"
    assert summary["headline_actual_brl"] == "323.00"


def test_tied_ranks_are_competition_ranks_and_top_sets_include_ties():
    baseline, evaluation = analysis.periods("2020-04")
    actual = {(baseline[0], c): cents for c, cents in [("b", 500), ("a", 500), ("c", 200), ("z", 0)]}
    # .01 target rounding makes a/b = 501 cents over the three months.
    result = analysis.calculate(actual, baseline, evaluation, {})
    assert [selected(result, c)["rank"] for c in ["a", "b", "c", "z"]] == [1, 1, 3, None]
    assert [r["category_key"] for r in result["categories"] if r["scope"] == "ALL"
            and r["uplift_pct"] == 0] == ["a", "b", "c", "z"]


def test_empty_movements_and_no_positive_shortfalls_are_valid():
    baseline, evaluation = analysis.periods("2020-04")
    actual = {(m, "a"): 0 for m in baseline+evaluation}
    result = analysis.calculate(actual, baseline, evaluation, {})
    assert result["movements"] == []
    assert result["actual_only"] == []
    assert all(c["mean_absolute_rank_movement"] is None for c in result["comparisons"])


@pytest.fixture
def dataset(tmp_path):
    raw = tmp_path/"raw"
    raw.mkdir()
    orders = [[f"o{m}", "delivered", f"2020-{m:02}-15 12:00:00"] for m in range(1, 7)]
    orders.append(["cancel", "canceled", "2020-04-16 12:00:00"])
    items = []
    for m in range(1, 7):
        values = [("a", "100.00"), ("b", "100.00"), ("c", "10.00"), ("missing", "5.00"), ("zero", "0.00")] if m <= 3 else [
            ("a", {4: "50.00", 5: "150.00", 6: "100.00"}[m]),
            ("b", {4: "110.00", 5: "90.00", 6: "100.00"}[m]),
        ]
        if m == 4:
            values += [("missing", "5.00"), ("zero", "3.00"), ("new", "7.00")]
        items += [[f"o{m}", str(i), category, value] for i, (category, value) in enumerate(values, 1)]
    items.append(["cancel", "1", "a", "9999.99"])
    products = [[c, "" if c == "missing" else c] for c in ["a", "b", "c", "missing", "zero", "new"]]
    tables = [
        (["order_id", "order_status", "order_purchase_timestamp"], orders),
        (["order_id", "order_item_id", "product_id", "price"], items),
        (["product_id", "product_category_name"], products),
        (["product_category_name", "product_category_name_english"], [["a", "Category A"]]),
    ]
    db = tmp_path/"fixture.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("create schema bronze; create schema analytics")
        con.execute("""create table bronze.olist_ingestion_audit (
            target_table varchar, source_sha256 varchar, source_bytes bigint,
            source_row_count bigint, bronze_row_count bigint,
            ingested_at_utc timestamptz, run_id varchar)""")
        for (table, filename, silver, _), (headers, records) in zip(analysis.SOURCES, tables):
            path = raw/filename
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(headers)
                writer.writerows(records)
            con.execute(f"create table bronze.{table} as select * from read_csv(?, header=true, all_varchar=true)", [str(path)])
            selection = "*"
            if table == "olist_orders":
                selection = "order_id, order_status, cast(order_purchase_timestamp as timestamp) order_purchase_timestamp"
            elif table == "olist_order_items":
                selection = "order_id || '|' || order_item_id as order_item_key, order_id, product_id, cast(price as decimal(18,2)) price"
            elif table == "olist_products":
                selection = "product_id, nullif(product_category_name, '') product_category_name"
            con.execute(f"create table analytics.{silver} as select {selection} from bronze.{table}")
            con.execute("insert into bronze.olist_ingestion_audit values (?, ?, ?, ?, ?, '2020-08-01 00:00:00+00', 'synthetic-run')",
                        ["bronze."+table, analysis.sha256(path), path.stat().st_size, len(records), len(records)])
        con.execute("create table analytics.int_olist_products_enriched as select * from analytics.stg_olist_products")
    return raw, db, tmp_path/"output"


def test_full_fixture_run_reconciles_and_is_repeatable_without_db_writes(dataset):
    raw, db, output = dataset
    original = analysis.sha256(db)
    first = analysis.run(db, raw, output, "2020-04", "Synthetic fixture, not business data")
    second = analysis.run(db, raw, output.with_name("output2"), "2020-04", "Synthetic fixture, not business data")
    assert first["warehouse_sha256_after"] == analysis.sha256(db) == original
    assert first["analysis_version"] == second["analysis_version"]
    assert first["output_sha256"] == second["output_sha256"]
    assert first["sources"][0]["audit_utc"].endswith("+00")
    result = json.loads((output/"results.json").read_text())
    assert selected(result, "a")["shortfall_cents"] == 5000
    assert selected(result, "b")["shortfall_cents"] == 1000
    assert selected(result, "c")["shortfall_cents"] == 3000
    assert selected(result, analysis.MISSING)["shortfall_cents"] == 1000
    assert selected(result, "a")["category_label"] == "Category A"
    assert selected(result, "b")["category_label"] == "b"  # unmapped retained
    assert result["actual_only"][0]["actual_brl"] == "7.00"
    assert "9999" not in (output/"scenario_summary.csv").read_text()
    with pytest.raises(ValueError, match="Output already exists"):
        analysis.run(db, raw, output, "2020-04", "Synthetic fixture")
    assert first["output_sha256"] == json.loads((output/"manifest.json").read_text())["output_sha256"]


@pytest.mark.parametrize("failure", ["hash", "join", "silver_value", "missing_month", "coverage", "output_in_raw"])
def test_failures_leave_no_success_output(dataset, failure):
    raw, db, output = dataset
    start, note = "2020-04", "Synthetic fixture"
    if failure == "hash":
        with (raw/analysis.SOURCES[0][1]).open("a") as stream:
            stream.write("\n")
    elif failure in ("join", "silver_value"):
        with duckdb.connect(str(db)) as con:
            if failure == "join":
                con.execute("insert into analytics.int_olist_products_enriched select * from analytics.int_olist_products_enriched limit 1")
            else:
                con.execute("update analytics.stg_olist_order_items set price=price+1 where order_item_key='o1|1'")
    elif failure == "missing_month":
        start = "2020-05"
    elif failure == "coverage":
        note = " "
    else:
        output = raw/"output"
    before = analysis.sha256(db)
    with pytest.raises(ValueError):
        analysis.run(db, raw, output, start, note)
    assert not output.exists()
    assert analysis.sha256(db) == before


def test_cli_and_required_coverage_note(dataset):
    raw, db, output = dataset
    command = [sys.executable, str(Path(analysis.__file__)), "--warehouse", str(db),
               "--raw-dir", str(raw), "--output-dir", str(output), "--evaluation-start", "2020-04"]
    missing = subprocess.run(command, capture_output=True, text=True)
    assert missing.returncode == 2
    assert not output.exists()
    success = subprocess.run(command+["--coverage-note", "Synthetic fixture"], capture_output=True, text=True)
    assert success.returncode == 0, success.stderr
    assert (output/"manifest.json").is_file()


def test_empty_optional_exports_still_have_headers(dataset):
    raw, db, output = dataset
    # Use no actual-only category and zero prices in both independent routes.
    items_path = raw/analysis.SOURCES[1][1]
    with items_path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        records = [dict(r, price="0.00", product_id="a") for r in reader]
        headers = reader.fieldnames
    with items_path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)
    with duckdb.connect(str(db)) as con:
        con.execute("update analytics.stg_olist_order_items set price=0, product_id='a'")
        con.execute("update bronze.olist_order_items set price='0.00', product_id='a'")
        con.execute("update bronze.olist_ingestion_audit set source_sha256=?,source_bytes=? where target_table='bronze.olist_order_items'",
                    [analysis.sha256(items_path), items_path.stat().st_size])
    analysis.run(db, raw, output, "2020-04", "Synthetic fixture")
    assert (output/"rank_movements.csv").read_text().strip().startswith("scope,from_pct,")
    assert len((output/"rank_movements.csv").read_text().splitlines()) == 1
    assert len((output/"actual_only.csv").read_text().splitlines()) == 1
