from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from src.utils.backup_restore import (
    BackupRestoreError,
    backup_state,
    restore_backup,
)


def _broker_state(version: int = 2) -> dict:
    state = {
        "state_schema_version": version,
        "emergency_liquidation_pending": {"AAA": {"intent": "pending"}},
        "emergency_liquidation_unresolved": {"BBB": {"intent": "unknown"}},
        "order_submission_unresolved": {"CCC": {"client_order_id": "c-1"}},
        "order_submission_confirmed": {"DDD": {"broker_order_id": "b-1"}},
        "unknown_nested_field": {"preserve": [1, {"x": True}]},
    }
    if version == 2:
        state["state_revision"] = 5
        state["corporate_action_reconciliation"] = {"CA-1": {"status": "pending"}}
        state["opg_batches"] = {"batch-1": {"status": "unresolved"}}
    return state


def _make_sqlite(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            PRAGMA foreign_keys=ON;
            CREATE TABLE runs (
                run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT,
                mode TEXT NOT NULL, branch TEXT, commit_sha TEXT, status TEXT NOT NULL,
                meta TEXT NOT NULL, owner_pid INTEGER, owner_start_ticks TEXT
            );
            CREATE TABLE events (
                id INTEGER PRIMARY KEY, ts TEXT NOT NULL, run_id TEXT NOT NULL,
                source TEXT NOT NULL, agent_id TEXT, event_type TEXT NOT NULL,
                level TEXT NOT NULL, symbol TEXT, message TEXT NOT NULL, payload TEXT NOT NULL,
                FOREIGN KEY(run_id) REFERENCES runs(run_id)
            );
            CREATE TABLE snapshots (
                id INTEGER PRIMARY KEY, ts TEXT NOT NULL, run_id TEXT NOT NULL,
                source TEXT NOT NULL, portfolio_value REAL, cash REAL, equity REAL,
                drawdown REAL, exposure REAL, regime TEXT, positions_json TEXT,
                payload TEXT NOT NULL, FOREIGN KEY(run_id) REFERENCES runs(run_id)
            );
            INSERT INTO runs(run_id, started_at, mode, status, meta)
                VALUES ('run-1', '2026-01-01T00:00:00Z', 'paper', 'running', '{}');
            INSERT INTO events(ts, run_id, source, event_type, level, message, payload)
                VALUES ('2026-01-01T00:00:01Z', 'run-1', 'test', 'fixture', 'INFO', 'kept', '{}');
            """
        )


def _backup(root: Path, target: Path, **kwargs):
    environ = {"STMAA_BROKER_STATE_FILE": str(
        root / "logs" / "execution" / "broker_state.json"
    )}
    environ.update(kwargs.pop("environ", {}))
    return backup_state(
        root,
        target,
        quiescence_attested=True,
        process_listing=lambda: [],
        environ=environ,
        **kwargs,
    )


def test_backup_restore_preserves_safety_state_and_sqlite_rows(tmp_path: Path):
    root = tmp_path / "checkout with spaces"
    (root / "logs/execution").mkdir(parents=True)
    (root / "logs/execution/broker_state.json").write_text(
        json.dumps(_broker_state()), encoding="utf-8"
    )
    _make_sqlite(root / "logs/stmaa.db")
    (root / "logs/hub_state.json").write_text('{"status":"fixture"}', encoding="utf-8")

    archive = tmp_path / "archive"
    manifest = _backup(root, archive)
    assert manifest["quiescence"]["status"] == "operator_attested"
    assert {entry["role"] for entry in manifest["entries"]} == {
        "broker_state", "sqlite_audit_db", "monitoring_snapshot"
    }

    restored = tmp_path / "restored"
    report = restore_backup(archive, restored)
    assert report["validation"] == "passed"
    assert json.loads((restored / "logs/execution/broker_state.json").read_text()) == _broker_state()
    with sqlite3.connect(restored / "logs/stmaa.db") as connection:
        assert connection.execute("SELECT message FROM events").fetchone() == ("kept",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert json.loads((restored / "logs/hub_state.json").read_text()) == {"status": "fixture"}


def test_v1_broker_state_keeps_legacy_absence_without_migration(tmp_path: Path):
    root = tmp_path / "repo"
    state = _broker_state(version=1)
    (root / "logs/execution").mkdir(parents=True)
    (root / "logs/execution/broker_state.json").write_text(json.dumps(state))
    archive = tmp_path / "archive"
    _backup(root, archive)
    restored = tmp_path / "restored"
    restore_backup(archive, restored)
    actual = json.loads((restored / "logs/execution/broker_state.json").read_text())
    assert actual == state
    assert "state_revision" not in actual
    assert "opg_batches" not in actual
    assert "corporate_action_reconciliation" not in actual


def test_v1_with_opg_batches_is_rejected(tmp_path: Path):
    root = tmp_path / "repo"
    state = _broker_state(version=1)
    state["opg_batches"] = {}
    (root / "logs/execution").mkdir(parents=True)
    (root / "logs/execution/broker_state.json").write_text(json.dumps(state))
    with pytest.raises(BackupRestoreError, match="v1"):
        _backup(root, tmp_path / "archive")


def test_attestation_and_process_check_fail_closed(tmp_path: Path):
    root = tmp_path / "repo"
    with pytest.raises(BackupRestoreError, match="attestation"):
        backup_state(root, tmp_path / "archive", quiescence_attested=False)
    with pytest.raises(BackupRestoreError, match="writer"):
        backup_state(
            root, tmp_path / "archive", quiescence_attested=True,
            process_listing=lambda: ["123 python /checkout/trade.py"],
        )
    with pytest.raises(BackupRestoreError, match="enumerate"):
        backup_state(
            root, tmp_path / "archive", quiescence_attested=True,
            process_listing=lambda: (_ for _ in ()).throw(OSError("ps unavailable")),
        )


def test_missing_optional_files_are_explicit(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    archive = tmp_path / "archive"
    manifest = _backup(root, archive)
    entries = {item["role"]: item for item in manifest["entries"]}
    assert entries["broker_state"]["present"] is False
    assert entries["sqlite_audit_db"]["present"] is False
    assert entries["monitoring_snapshot"]["present"] is False
    report = restore_backup(archive, tmp_path / "restored")
    assert set(report["absent_optional_roles"]) == {
        "broker_state", "sqlite_audit_db", "monitoring_snapshot"
    }


def test_payload_tampering_is_detected_before_restore(tmp_path: Path):
    root = tmp_path / "repo"
    (root / "logs/execution").mkdir(parents=True)
    (root / "logs/execution/broker_state.json").write_text(json.dumps(_broker_state()))
    archive = tmp_path / "archive"
    _backup(root, archive)
    payload = archive / "payload/logs/execution/broker_state.json"
    payload.write_text("{}")
    with pytest.raises(BackupRestoreError, match="payload validation"):
        restore_backup(archive, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_restore_rejects_nonempty_destination_and_manifest_traversal(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    archive = tmp_path / "archive"
    _backup(root, archive)
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("keep")
    with pytest.raises(BackupRestoreError, match="empty directory"):
        restore_backup(archive, occupied)
    manifest_path = archive / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["entries"][0]["path"] = "payload/../../escape"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(BackupRestoreError, match="unsafe"):
        restore_backup(archive, tmp_path / "restored")


def test_symlink_source_is_rejected(tmp_path: Path):
    root = tmp_path / "repo"
    (root / "logs/execution").mkdir(parents=True)
    external = tmp_path / "external.json"
    external.write_text(json.dumps(_broker_state()))
    (root / "logs/execution/broker_state.json").symlink_to(external)
    with pytest.raises(BackupRestoreError, match="symlink"):
        _backup(root, tmp_path / "archive")


def test_backup_never_overwrites_existing_destination(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    target = tmp_path / "archive"
    target.mkdir()
    (target / "sentinel").write_text("keep")
    with pytest.raises(BackupRestoreError, match="must not already exist"):
        _backup(root, target)
    assert (target / "sentinel").read_text() == "keep"


def test_ppo_manifest_and_exact_content_addressed_generation_round_trip(tmp_path: Path):
    root = tmp_path / "repo"
    model_dir = root / "models"
    model_dir.mkdir(parents=True)
    model_bytes = b"synthetic PPO artifact bytes"
    digest = hashlib.sha256(model_bytes).hexdigest()
    artifact_name = f"custom_policy.{digest}.zip"
    (model_dir / artifact_name).write_bytes(model_bytes)
    manifest = {
        "contract_version": 7,
        "state_dim": 7,
        "observation_contract": "dimensionless_ohlc_features_v1",
        "model_sha256": digest,
        "artifact_file": artifact_name,
    }
    (model_dir / "custom_policy.zip.metadata.json").write_text(json.dumps(manifest))
    archive = tmp_path / "archive"
    _backup(root, archive, include_ppo=True, model_path="models/custom_policy.zip")
    restored = tmp_path / "restored"
    restore_backup(archive, restored)
    assert (restored / "models" / artifact_name).read_bytes() == model_bytes
    assert json.loads(
        (restored / "models/custom_policy.zip.metadata.json").read_text()
    ) == manifest


def test_v2_requires_opg_batches_and_broker_corruption_fails_closed(tmp_path: Path):
    root = tmp_path / "repo"
    state = _broker_state(version=2)
    del state["opg_batches"]
    (root / "logs/execution").mkdir(parents=True)
    (root / "logs/execution/broker_state.json").write_text(json.dumps(state))
    with pytest.raises(BackupRestoreError, match="OPG"):
        _backup(root, tmp_path / "archive")

    (root / "logs/execution/broker_state.json").write_text("{broken")
    with pytest.raises(BackupRestoreError, match="invalid JSON"):
        _backup(root, tmp_path / "archive")


def test_manifest_rejects_duplicate_entries_and_unlisted_payloads(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    archive = tmp_path / "archive"
    _backup(root, archive)
    manifest_path = archive / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["entries"][1]["role"] = manifest["entries"][0]["role"]
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(BackupRestoreError, match="duplicate"):
        restore_backup(archive, tmp_path / "restored")

    _backup(root, tmp_path / "archive-2")
    (tmp_path / "archive-2/payload/unlisted.bin").write_bytes(b"unexpected")
    with pytest.raises(BackupRestoreError, match="unlisted"):
        restore_backup(tmp_path / "archive-2", tmp_path / "restored-2")


def test_staging_publication_failures_leave_no_usable_destination(tmp_path: Path, monkeypatch):
    from src.utils import backup_restore

    root = tmp_path / "repo"
    root.mkdir()
    archive = tmp_path / "archive"

    def fail_replace(*args, **kwargs):
        raise OSError("injected publish failure")

    monkeypatch.setattr(backup_restore.os, "replace", fail_replace)
    with pytest.raises(OSError, match="injected"):
        _backup(root, archive)
    assert not archive.exists()
    assert not list(tmp_path.glob(".archive.staging-*"))

    monkeypatch.undo()
    _backup(root, archive)
    restored = tmp_path / "restored"
    monkeypatch.setattr(backup_restore.os, "replace", fail_replace)
    with pytest.raises(OSError, match="injected"):
        restore_backup(archive, restored)
    assert not restored.exists()
    assert not list(tmp_path.glob(".restored.restore-*"))
