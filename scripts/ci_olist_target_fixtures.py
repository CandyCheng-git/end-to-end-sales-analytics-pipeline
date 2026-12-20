"""Synthetic fixed-snapshot inputs for M4 target CI; never use original CSVs."""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from pathlib import Path

import duckdb

try:
    from . import ci_olist_gold_fixtures as core
    from .generate_olist_targets import ROOT, SOURCE_SCHEMAS, inspect_csv, sha256_file
    from .ingest_olist import ingest_olist
except ImportError:
    import ci_olist_gold_fixtures as core
    from generate_olist_targets import ROOT, SOURCE_SCHEMAS, inspect_csv, sha256_file
    from ingest_olist import ingest_olist


def seed(directory=None, db_path=None):
    data = core.fixtures()
    data["olist_products"].append(("pnew", "new_category", "", "", "", "", "", "", ""))
    for key, stamp, product, price in [
        ("t1", "2018-04-01 00:00:00", "p1", "20.00"),
        ("t2", "2018-04-30 23:59:59", "pnew", "8.00"),
        ("t3", "2018-05-01 00:00:00", "p2", "0.00"),
    ]:
        data["olist_orders"].append((key, "c1", "delivered", stamp, "", "", "", ""))
        data["olist_order_items"].append((key, "1", product, "s1", "", price, "0.00"))
    directory = Path(directory) if directory else ROOT / "data/ci/target-source"
    directory.mkdir(parents=True, exist_ok=True)
    files = {}
    for filename, (table, headers) in SOURCE_SCHEMAS.items():
        with (directory / filename).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(data[table])
        rows, size, digest = inspect_csv(directory / filename, headers)
        files[filename] = {"rows": rows, "bytes": size, "sha256": digest}
    lock = {"snapshot_id": "synthetic-ci-only", "comparison_scope": "fixed_historical_snapshot",
            "source_coverage_confirmed": False, "rule_version": "1",
            "baseline_months": ["2018-01-01", "2018-02-01", "2018-03-01"],
            "evaluation_months": ["2018-04-01", "2018-05-01", "2018-06-01"], "source_files": files}
    (directory / "snapshot-lock.json").write_text(json.dumps(lock, indent=2), encoding="utf-8")
    ingest_olist(directory, db_path or ROOT / "data/ci/sales.duckdb")
    print("Seeded synthetic target inputs; snapshot lock under data/ci/target-source")


def reject():
    """Each bad runtime seed must produce a dbt test failure, not a SQL error."""
    db = ROOT / "data/ci/sales.duckdb"
    cases = [
        ("empty_targets", "delete from analytics.seed_olist_sales_targets"),
        ("negative_target", "update analytics.seed_olist_sales_targets set target_gmv_brl=-1"),
        ("mixed_version", "update analytics.seed_olist_sales_targets set target_version='wrong' where category_key='eletronicos'"),
        ("upstream_claim", "update analytics.seed_olist_snapshot_months set source_coverage_confirmed=true"),
        ("unavailable_month", "update analytics.seed_olist_snapshot_months set snapshot_month_available=false where month_start='2018-05-01'"),
        ("wrong_target", "update analytics.seed_olist_sales_targets set target_gmv_brl=target_gmv_brl+0.01"),
    ]
    tables = ["seed_olist_sales_targets", "seed_olist_snapshot_months"]
    with duckdb.connect(str(db)) as conn:
        original = {t: conn.execute(f"select * from analytics.{t}").fetchall() for t in tables}
    try:
        for name, mutation in cases:
            with duckdb.connect(str(db)) as conn:
                conn.execute(mutation)
            env = dict(os.environ, DBT_DUCKDB_PATH=str(db))
            result = subprocess.run(["dbt", "test", "--project-dir", "dbt", "--profiles-dir", ".",
                "--target-path", str(ROOT / "data/ci/target-rejection"),
                "--log-path", str(ROOT / "data/ci/target-rejection-logs"),
                "--select", "olist_target_contract", "olist_target_baseline"],
                cwd=ROOT, env=env, capture_output=True, text=True)
            receipt = json.loads((ROOT / "data/ci/target-rejection/run_results.json").read_text())
            statuses = [r["status"] for r in receipt["results"]]
            assert result.returncode == 1 and "fail" in statuses and "error" not in statuses, (name, result.stdout, result.stderr)
            print(f"PASS rejected {name}: {statuses}")
            with duckdb.connect(str(db)) as conn:
                for table, values in original.items():
                    conn.execute(f"delete from analytics.{table}")
                    conn.executemany(f"insert into analytics.{table} values ({','.join('?' for _ in values[0])})", values)
    finally:
        with duckdb.connect(str(db)) as conn:
            for table, values in original.items():
                conn.execute(f"delete from analytics.{table}")
                conn.executemany(f"insert into analytics.{table} values ({','.join('?' for _ in values[0])})", values)
    directory = (ROOT / "dbt" / os.environ["DBT_OLIST_SEED_DIR"]).resolve()
    before = {p.name: sha256_file(p) for p in directory.glob("*.csv")}
    assert before, "Guard check requires the generated fixture bundle"
    env = dict(os.environ, DBT_DUCKDB_PATH=str(db), DBT_OLIST_SEED_DIR=str(directory))
    result = subprocess.run(["dbt", "seed", "--project-dir", "dbt", "--profiles-dir", ".",
        "--target-path", str(ROOT / "data/ci/absolute-path-rejection"),
        "--log-path", str(ROOT / "data/ci/absolute-path-rejection-logs"),
        "--select", "tag:olist_targets"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "must be relative" in result.stdout + result.stderr
    assert before == {p.name: sha256_file(p) for p in directory.glob("*.csv")}
    print("PASS rejected absolute seed path; bundle bytes preserved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["seed", "reject"])
    args = parser.parse_args()
    {"seed": seed, "reject": reject}[args.action]()
