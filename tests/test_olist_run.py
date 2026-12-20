"""Publication fault injection; real dbt/export reconciliation runs in fixture CI."""
import json
from datetime import date
from decimal import Decimal

import pytest

from scripts import run_olist as runner
from scripts.export_olist import cell, NULL


@pytest.mark.parametrize("value,kind,expected", [
    (None, "brl", NULL), (Decimal("0"), "brl", "0.00"),
    (Decimal("-1.2"), "brl", "-1.20"), (2.0, "ratio", "2.000000000000"),
    (Decimal("0.1234567890125"), "ratio", "0.123456789013"),
    (True, "bool", "true"), (False, "bool", "false"),
    (date(2018, 7, 1), "date", "2018-07-01"), (0, "int", "0"),
    ("", "text", ""), ("ação, café", "text", "ação, café"),
])
def test_export_format(value, kind, expected):
    assert cell(value, kind) == expected


@pytest.mark.parametrize("value,kind", [(Decimal("1.001"), "brl"), (float("nan"), "brl"),
    (float("inf"), "ratio"), (1, "bool"), (True, "int"), ("2018-07-01", "date"), (NULL, "text")])
def test_export_rejects_loss_and_ambiguous_values(value, kind):
    with pytest.raises(ValueError):
        cell(value, kind)


@pytest.fixture
def publication(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    source = tmp_path / "source"
    source.mkdir()
    lock = source / "lock.json"
    lock.write_text("{}")
    root = tmp_path / "data/processed/release"
    root.mkdir(parents=True)
    (root / "current.json").write_text('{"run_id":"previous"}')
    previous = root / "releases/previous/exports"
    previous.mkdir(parents=True)
    (previous / "performance.csv").write_bytes(b"last good result\n")
    events = []

    def event(name, result=None):
        def call(*args, **kwargs):
            events.append(name)
            return result
        return call

    monkeypatch.setattr(runner, "preflight", event("preflight", {"snapshot_id": "fixture", "evaluation_months": ["2018-07-01"]}))

    def ingest(data, db):
        events.append("ingestion")
        db.write_bytes(b"fresh isolated warehouse")

    monkeypatch.setattr(runner, "ingest_olist", ingest)
    monkeypatch.setattr(runner, "dbt_step", lambda stage, name, *args: event(name, {} )())
    monkeypatch.setattr(runner.targets, "generate", event("targets", {"target_version": "fixture-v1"}))
    monkeypatch.setattr(runner.targets, "verify_bundle", event("bundle_check"))
    monkeypatch.setattr(runner, "check", event("independent", {}))
    monkeypatch.setattr(runner, "export_checked", event("exports", {"outputs": {}}))
    monkeypatch.setattr(runner, "code_hashes", lambda: {})
    monkeypatch.setattr(runner, "runtime_versions", lambda: {})
    return source, lock, root, events


def test_complete_run_switches_one_pointer_and_keeps_previous(publication):
    source, lock, root, events = publication
    pointer = runner.run(source, lock, root, command=["fixture"])
    assert json.loads((root / "current.json").read_text()) == pointer
    release = root / pointer["release"]
    assert (release / "sales.duckdb").read_bytes() == b"fresh isolated warehouse"
    assert runner.sha256_file(release / "manifest.json") == pointer["manifest_sha256"]
    assert events == ["preflight", "ingestion", "silver", "targets", "bundle_check", "seed", "gold", "independent", "exports", "preflight", "bundle_check"]
    assert (root / "releases/previous/exports/performance.csv").read_bytes() == b"last good result\n"
    assert not (root / ".run.lock").exists()


@pytest.mark.parametrize("failure", ["ingestion", "silver", "targets", "bundle_check", "seed", "gold", "independent", "exports", "final_source", "pointer"])
def test_any_failure_retains_last_good_release(publication, monkeypatch, failure):
    source, lock, root, events = publication
    before = (root / "current.json").read_bytes()

    def fail(*args, **kwargs):
        raise ValueError("injected " + failure)

    if failure in {"silver", "seed", "gold"}:
        original = runner.dbt_step
        monkeypatch.setattr(runner, "dbt_step", lambda stage, name, *args: fail() if name == failure else original(stage, name, *args))
    elif failure == "pointer":
        monkeypatch.setattr(runner.os, "replace", fail)
    elif failure == "final_source":
        original = runner.preflight
        monkeypatch.setattr(runner, "preflight", lambda *args: fail() if "exports" in events else original(*args))
    else:
        owner, attribute = {"ingestion": (runner, "ingest_olist"), "targets": (runner.targets, "generate"),
            "bundle_check": (runner.targets, "verify_bundle"), "independent": (runner, "check"),
            "exports": (runner, "export_checked")}[failure]
        monkeypatch.setattr(owner, attribute, fail)
    with pytest.raises(ValueError, match="injected"):
        runner.run(source, lock, root)
    assert (root / "current.json").read_bytes() == before
    assert (root / "releases/previous/exports/performance.csv").read_bytes() == b"last good result\n"
    assert not list((root / "releases").glob(".pending-*"))
    assert not (root / ".run.lock").exists()
    assert not list(root.glob(".current-*"))
    if failure in {"ingestion", "silver", "targets", "bundle_check", "seed", "gold", "independent"}:
        assert "exports" not in events


def test_concurrent_run_is_refused_without_removing_lock(publication):
    source, lock, root, events = publication
    mutex = root / ".run.lock"
    mutex.write_text("another publisher")
    with pytest.raises(FileExistsError):
        runner.run(source, lock, root)
    assert mutex.read_text() == "another publisher"
    assert events == ["preflight"]


def test_unsafe_output_is_refused_before_reading_sources(publication):
    source, lock, root, events = publication
    with pytest.raises(ValueError, match="Release root"):
        runner.run(source, lock, source)
    assert not events


def test_dbt_nonzero_stops_before_receipt(tmp_path, monkeypatch):
    import subprocess
    def failure(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])
    monkeypatch.setattr(runner.subprocess, "run", failure)
    with pytest.raises(subprocess.CalledProcessError):
        runner.dbt_step(tmp_path, "gold", "build", ["tag:olist_core"], {})


@pytest.mark.parametrize("statuses", [[], ["success", "fail"], ["success", "skipped"], ["warn"]])
def test_dbt_receipt_cannot_hide_required_failure(tmp_path, monkeypatch, statuses):
    directory = tmp_path / "gold"
    directory.mkdir()
    (directory / "run_results.json").write_text(json.dumps({"results": [{"status": s} for s in statuses]}))
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(ValueError, match="did not pass completely"):
        runner.dbt_step(tmp_path, "gold", "build", ["tag:olist_core"], {})


@pytest.mark.parametrize("field,value", [("kaggle_version", 7), ("storage_artifact", "195341"),
    ("snapshot_id", "other"), ("baseline_months", ["2018-01-01", "2018-02-01", "2018-03-01"])])
def test_production_lock_cannot_change_release_or_periods(tmp_path, field, value):
    lock = json.loads((runner.ROOT / "config/olist_fixed_snapshot.json").read_text())
    lock[field] = value
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock))
    with pytest.raises(ValueError):
        runner.preflight(path, tmp_path)
