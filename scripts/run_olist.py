"""Rebuild and publish one checked Olist snapshot; retain the last good release."""
from __future__ import annotations

import argparse
import calendar
import json
import os
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

import duckdb

try:
    from . import generate_olist_targets as targets
    from .check_olist_targets import check
    from .export_olist import export_checked
    from .ingest_olist import ingest_olist, inspect_csv, SOURCE_SCHEMAS, sha256_file
except ImportError:
    import generate_olist_targets as targets
    from check_olist_targets import check
    from export_olist import export_checked
    from ingest_olist import ingest_olist, inspect_csv, SOURCE_SCHEMAS, sha256_file

ROOT = Path(__file__).resolve().parents[1]


def preflight(lock_path, data_dir):
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    targets.validate_lock(lock)
    if lock.get("source_dataset") == "olistbr/brazilian-ecommerce" or lock["snapshot_id"] == "olist-kaggle-v2-2669146":
        identity = {"snapshot_id": "olist-kaggle-v2-2669146", "source_dataset": "olistbr/brazilian-ecommerce",
                    "kaggle_version": 2, "storage_artifact": "2669146",
                    "baseline_months": ["2018-02-01", "2018-03-01", "2018-04-01"],
                    "evaluation_months": ["2018-05-01", "2018-06-01", "2018-07-01"]}
        if any(lock.get(key) != value for key, value in identity.items()):
            raise ValueError("Olist release identity or fixed comparison periods differ")
    for filename, (_, headers) in SOURCE_SCHEMAS.items():
        rows, size, digest = inspect_csv(data_dir / filename, headers)
        if lock["source_files"][filename] != {"rows": rows, "bytes": size, "sha256": digest}:
            raise ValueError(f"Snapshot fingerprint mismatch: {filename}")
    return lock


def dbt_step(stage, name, action, selection, env, variables=None):
    command = ["dbt", action, "--project-dir", "dbt", "--profiles-dir", ".",
               "--target-path", str(stage / name), "--log-path", str(stage / (name + "-logs")),
               "--warn-error", "--indirect-selection", "cautious", "--select", *selection]
    if action == "seed":
        command.append("--full-refresh")
    if variables:
        command.extend(["--vars", json.dumps(variables)])
    subprocess.run(command, cwd=ROOT, env=env, check=True)
    receipt = json.loads((stage / name / "run_results.json").read_text(encoding="utf-8"))
    results = receipt["results"]
    if not results or any(r["status"] not in {"success", "pass"} for r in results):
        raise ValueError(f"Required dbt step did not pass completely: {name}")
    return {"command": command, "results": len(results),
            "run_results_sha256": sha256_file(stage / name / "run_results.json")}


def validate_output_root(output_root, data_dir):
    allowed = [ROOT / "data/ci", ROOT / "data/processed"]
    if not any(output_root.is_relative_to(p.resolve()) and output_root != p.resolve() for p in allowed):
        raise ValueError("Release root must be below data/ci/ or data/processed/")
    if data_dir.is_relative_to(output_root) or output_root.is_relative_to(data_dir):
        raise ValueError("Source and publication paths must be separate")


def run(data_dir, lock_path, output_root, command=None):
    if sys.flags.optimize:
        raise ValueError("Run without Python optimization: independent assertions are required")
    data_dir, lock_path, output_root = [Path(p).resolve() for p in (data_dir, lock_path, output_root)]
    validate_output_root(output_root, data_dir)
    lock = preflight(lock_path, data_dir)
    initial_code = code_hashes()
    output_root.mkdir(parents=True, exist_ok=True)
    # An exclusive file prevents two publishers racing the current pointer.
    mutex = output_root / ".run.lock"
    with mutex.open("x", encoding="utf-8") as stream:
        stream.write(f"pid={os.getpid()}\n")
    run_id = uuid4().hex
    releases = output_root / "releases"
    stage = releases / (".pending-" + run_id)
    pointer_tmp = output_root / (".current-" + run_id + ".json")
    try:
        stage.mkdir(parents=True)
        db = stage / "sales.duckdb"
        ingest_olist(data_dir, db)
        env = dict(os.environ, DBT_DUCKDB_PATH=str(db), DBT_OLIST_SEED_DIR="seeds")
        steps = {"silver": dbt_step(stage, "silver", "build", ["stg_olist_*", "int_olist_*"], env)}
        bundle = stage / "targets"
        # Record the exact lock used; no dependency on a mutable external lock after preflight.
        frozen_lock = stage / "snapshot-lock.json"
        frozen_lock.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
        target_manifest = targets.generate(frozen_lock, data_dir, db, bundle, command=command)
        targets.verify_bundle(bundle)
        env["DBT_OLIST_SEED_DIR"] = Path(os.path.relpath(bundle, ROOT / "dbt")).as_posix()
        steps["seed"] = dbt_step(stage, "seed", "seed", ["tag:olist_targets"], env)
        last = date.fromisoformat(lock["evaluation_months"][-1])
        last = last.replace(day=calendar.monthrange(last.year, last.month)[1])
        steps["gold"] = dbt_step(stage, "gold", "build",
            ["stg_olist_*", "int_olist_*", "tag:olist_core", "tag:olist_targets"], env,
            {"olist_date_end": last.isoformat()})
        independent = check(data_dir, db, bundle)
        manifest = export_checked(data_dir, db, bundle, stage / "exports", independent)
        manifest.update({"run_id": run_id, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                         "command": command or sys.argv, "dbt_steps": steps,
                         "warehouse_sha256": sha256_file(db),
                         "code_sha256": initial_code,
                         "runtime": runtime_versions()})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # Recheck original bytes immediately before publishing a complete immutable release.
        if preflight(lock_path, data_dir) != lock:
            raise ValueError("Snapshot lock changed during run")
        if code_hashes() != initial_code:
            raise ValueError("Pipeline code changed during run")
        targets.verify_bundle(bundle)
        release = releases / run_id
        stage.rename(release)
        pointer = {"run_id": run_id, "release": f"releases/{run_id}",
                   "manifest_sha256": sha256_file(release / "manifest.json"),
                   "snapshot_id": lock["snapshot_id"], "target_version": target_manifest["target_version"]}
        pointer_tmp.write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
        os.replace(pointer_tmp, output_root / "current.json")
        return pointer
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        pointer_tmp.unlink(missing_ok=True)
        mutex.unlink(missing_ok=True)


def code_hashes():
    paths = sorted(set((ROOT / "scripts").glob("*.py")) | set((ROOT / "dbt").rglob("*.sql")) |
                   set((ROOT / "dbt/models").rglob("*.yml")) | {ROOT / "dbt/dbt_project.yml", ROOT / "profiles.yml"})
    paths = [p for p in paths if not p.is_relative_to(ROOT / "dbt/target") and not p.is_relative_to(ROOT / "dbt/logs")]
    return {p.relative_to(ROOT).as_posix(): sha256_file(p) for p in paths}


def runtime_versions():
    from importlib.metadata import version
    return {"python": sys.version.split()[0], **{name: version(name) for name in ("duckdb", "dbt-core", "dbt-duckdb")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/raw/olist")
    parser.add_argument("--snapshot-lock", type=Path, default=ROOT / "config/olist_fixed_snapshot.json")
    parser.add_argument("--output-root", type=Path, default=ROOT / "data/processed/olist/m5")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.data_dir, args.snapshot_lock, args.output_root), indent=2))
    except (ValueError, OSError, AssertionError, KeyError, duckdb.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Olist run rejected; previous current.json retained: {exc}\n")


if __name__ == "__main__":
    main()
