"""Exercise M5 end to end with synthetic CSVs only, including publication failures."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

try:
    from . import run_olist as pipeline
    from .ci_olist_target_fixtures import seed
    from .export_olist import CONTRACTS, verify_exports, require
except ImportError:
    import run_olist as pipeline
    from ci_olist_target_fixtures import seed
    from export_olist import CONTRACTS, verify_exports, require

ROOT = Path(__file__).resolve().parents[1]


def main():
    work = ROOT / "data/ci/m5-acceptance"
    work.mkdir(parents=True, exist_ok=True)
    source = work / "source"
    seed(source, work / "fixture-seed.duckdb")
    lock_path = source / "snapshot-lock.json"
    output = work / "published"
    command = [sys.executable, str(ROOT / "scripts/run_olist.py"), "--data-dir", str(source),
               "--snapshot-lock", str(lock_path), "--output-root", str(output)]

    def execute(name, success):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        (work / (name + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
        require((result.returncode == 0) == success, f"Unexpected exit for {name}; see {work / (name + '.log')}")
        return result

    manifests = []
    releases = []
    for i in range(2):
        execute(f"rerun-{i+1}", True)
        pointer = json.loads((output / "current.json").read_text())
        release = output / pointer["release"]
        manifests.append(json.loads((release / "manifest.json").read_text()))
        releases.append(release)
    require(manifests[0]["target_version"] == manifests[1]["target_version"], "Rerun version differs")
    require(manifests[0]["outputs"] == manifests[1]["outputs"], "Rerun export bytes differ")
    require(manifests[0]["independent_reconciliation"] == manifests[1]["independent_reconciliation"], "Rerun amounts differ")
    before = (output / "current.json").read_bytes()
    prior_hashes = {p.relative_to(releases[1]).as_posix(): pipeline.sha256_file(p) for p in releases[1].rglob("*") if p.is_file()}
    file = source / "olist_order_items_dataset.csv"
    original = file.read_bytes()
    lock_bytes = lock_path.read_bytes()
    try:
        file.unlink()
        execute("missing-source", False)
        file.write_bytes(original + b"bad row\n")
        execute("malformed-source", False)
        file.write_bytes(original.replace(b"20.00", b"21.00"))
        execute("wrong-source-hash", False)
        file.write_bytes(original)
        lock = json.loads(lock_bytes)
        lock["source_coverage_confirmed"] = True
        lock_path.write_text(json.dumps(lock))
        execute("false-coverage-claim", False)
        lock_path.write_bytes(lock_bytes)
        # The lock matches the malformed amount, so a required dbt data test must stop this run.
        file.write_bytes(original.replace(b"20.00", b"-1.00"))
        lock = json.loads(lock_bytes)
        lock["source_files"][file.name].update(sha256=pipeline.sha256_file(file), bytes=file.stat().st_size)
        lock_path.write_text(json.dumps(lock))
        failure = execute("required-amount-test", False)
        require("FAIL" in failure.stdout, "Expected dbt data-test failure for negative amount")
    finally:
        file.write_bytes(original)
        lock_path.write_bytes(lock_bytes)
    require((output / "current.json").read_bytes() == before, "Failure changed publication pointer")
    require(prior_hashes == {p.relative_to(releases[1]).as_posix(): pipeline.sha256_file(p) for p in releases[1].rglob("*") if p.is_file()}, "Failure changed last good release")
    require(not list((output / "releases").glob(".pending-*")), "Failure left a partial staging release")
    manifest = manifests[1]
    bundle = pipeline.targets.verify_bundle(releases[1] / "targets")
    # Corrupt a COPY of each export, keeping the real release immutable.
    import shutil
    tampered = work / "tampered-exports"
    if tampered.exists():
        # Only known generated CSV files in our fixed evidence directory are replaced.
        for name in CONTRACTS:
            (tampered / name).unlink(missing_ok=True)
    tampered.mkdir(exist_ok=True)
    for name in CONTRACTS:
        shutil.copyfile(releases[1] / "exports" / name, tampered / name)
    for name in CONTRACTS:
        path = tampered / name
        data = path.read_bytes()
        path.write_bytes(data.split(b"\n", 1)[0] + b"\n")
        try:
            verify_exports(tampered, releases[1] / "sales.duckdb", bundle, manifest["independent_reconciliation"])
        except ValueError:
            pass
        else:
            raise ValueError(f"Missing export rows accepted: {name}")
        path.write_bytes(data)
    path = tampered / "performance.csv"
    original_export = path.read_bytes()
    for field, value in [("category_key", "wrong_key"), ("actual_gmv_brl", "999.00"),
                         ("target_version", "wrong-version"), ("achievement_ratio", "\\N")]:
        exported = pipeline.targets.read_rows(tampered, path.name)
        # Choose a positive-target cell so NULL ratio corruption is observable.
        selected = next(r for r in exported if r["achievement_ratio"] != "\\N")
        selected[field] = value
        pipeline.targets.write_csv(path, list(CONTRACTS[path.name]), exported)
        try:
            verify_exports(tampered, releases[1] / "sales.duckdb", bundle, manifest["independent_reconciliation"])
        except ValueError:
            pass
        else:
            raise ValueError(f"Export corruption accepted: {field}")
        path.write_bytes(original_export)
    import duckdb
    # DuckDB persists catalog-qualified view definitions; preserve the basename.
    db_copy = work / "corrupt-gold" / "sales.duckdb"
    db_copy.parent.mkdir(exist_ok=True)
    for mutation in ["update analytics.mart_olist_monthly_category_performance set category_key='wrong_key'",
                     "update analytics.mart_olist_monthly_category_performance set actual_gmv_brl=999"]:
        shutil.copyfile(releases[1] / "sales.duckdb", db_copy)
        with duckdb.connect(str(db_copy)) as conn:
            conn.execute(mutation)
        try:
            pipeline.check(source, db_copy, releases[1] / "targets")
        except AssertionError:
            pass
        else:
            raise ValueError("Independent checker accepted Gold corruption")
    print("M5 fixture acceptance: identical reruns; five CLI rejections; eight export and two Gold corruption rejections; previous release unchanged.")
    print(json.dumps({"outputs": manifest["outputs"], "independent": manifest["independent_reconciliation"]}, indent=2))


if __name__ == "__main__":
    main()
