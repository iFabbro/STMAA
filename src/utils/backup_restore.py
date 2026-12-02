"""Offline, fixture-friendly backup and restore for selected STMAA state.

This module never loads dotenv, contacts a broker, starts the trading loop, or
uses implicit checkout paths. Callers must provide the repository root.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Mapping

FORMAT = "stmaa-local-state-backup"
FORMAT_VERSION = 1
BROKER_REQUIRED_MAPS = (
    "emergency_liquidation_pending",
    "emergency_liquidation_unresolved",
    "order_submission_unresolved",
    "order_submission_confirmed",
)
SQLITE_TABLES = ("runs", "events", "snapshots")
KNOWN_WRITERS = (
    "trade.py",
    "hub.py",
    "train.py",
    "walk_forward",
    "paper_soak",
    "ppo_training",
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class BackupRestoreError(RuntimeError):
    """Backup or restore failed closed."""


def _regular_file(path: Path) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        raise BackupRestoreError(f"source is not a regular non-symlink file: {path.name}")
    return True


def _assert_no_symlink_components(path: Path, root: Path) -> None:
    root = root.absolute()
    path = path.absolute()
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise BackupRestoreError("source path escapes the approved repository root") from exc
    current = root
    if current.exists() and current.is_symlink():
        raise BackupRestoreError("repository root must not be a symlink")
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise BackupRestoreError(f"symlink path component is not allowed: {part}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupRestoreError(f"{label} is unreadable or invalid JSON") from exc
    if not isinstance(value, dict):
        raise BackupRestoreError(f"{label} must be a JSON object")
    return value


def _validate_broker_state(state: dict) -> None:
    version = state.get("state_schema_version")
    if type(version) is not int or version not in (1, 2):
        raise BackupRestoreError("broker state schema version is unsupported")
    revision = state.get("state_revision")
    if "state_revision" in state and (type(revision) is not int or revision < 0):
        raise BackupRestoreError("broker state revision is invalid")
    for key in BROKER_REQUIRED_MAPS:
        if not isinstance(state.get(key), dict):
            raise BackupRestoreError(f"broker state requires object map: {key}")
    for key in ("order_submission_unresolved", "order_submission_confirmed"):
        if any(not isinstance(item, dict) for item in state[key].values()):
            raise BackupRestoreError(f"broker state entries in {key} must be objects")
    if "corporate_action_reconciliation" in state and not isinstance(
        state["corporate_action_reconciliation"], dict
    ):
        raise BackupRestoreError("corporate_action_reconciliation must be an object")
    if version == 1 and "opg_batches" in state:
        raise BackupRestoreError("v1 broker state must not contain opg_batches")
    if version == 2:
        batches = state.get("opg_batches")
        if not isinstance(batches, dict) or any(
            not isinstance(item, dict) for item in batches.values()
        ):
            raise BackupRestoreError("v2 broker state requires an object map of OPG records")


def _sqlite_validate(path: Path) -> None:
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchall()
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise BackupRestoreError("SQLite validation failed") from exc
    if integrity != [("ok",)] or foreign_keys:
        raise BackupRestoreError("SQLite integrity or foreign-key validation failed")
    if not set(SQLITE_TABLES).issubset(tables):
        raise BackupRestoreError("SQLite database is missing expected STMAA tables")


def _process_listing() -> list[str]:
    if os.name == "nt":
        raise BackupRestoreError("read-only process enumeration is unavailable on this platform")
    command = ["ps", "-axo", "pid=,command="] if sys.platform == "darwin" else [
        "ps", "-eo", "pid=,args="
    ]
    try:
        result = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BackupRestoreError("unable to enumerate processes; refusing backup") from exc
    return result.stdout.splitlines()


def _check_quiescence(process_listing: Callable[[], list[str]] | None) -> None:
    try:
        lines = (process_listing or _process_listing)()
    except BackupRestoreError:
        raise
    except Exception as exc:
        raise BackupRestoreError("unable to enumerate processes; refusing backup") from exc
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise BackupRestoreError("process enumeration returned invalid data")
    for line in lines:
        lowered = line.lower()
        if any(re.search(rf"(?<![a-z0-9_]){re.escape(name)}(?![a-z0-9_])", lowered)
               for name in KNOWN_WRITERS):
            raise BackupRestoreError("known STMAA writer process detected; refusing backup")

def _copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise BackupRestoreError("O_NOFOLLOW is required for safe file copying")
    flags = os.O_RDONLY | nofollow
    fd = os.open(source, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise BackupRestoreError("payload source must be a regular file")
        with os.fdopen(fd, "rb") as src:
            fd = -1
            with target.open("xb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
    finally:
        if fd >= 0:
            os.close(fd)


def _sqlite_backup(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    source_connection = target_connection = None
    try:
        source_connection = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        target_connection = sqlite3.connect(target)
        source_connection.backup(target_connection)
        target_connection.commit()
        _sqlite_validate(target)
    except (sqlite3.Error, OSError) as exc:
        target.unlink(missing_ok=True)
        raise BackupRestoreError("SQLite online backup failed") from exc
    finally:
        if source_connection is not None:
            source_connection.close()
        if target_connection is not None:
            target_connection.close()


def _entry(role: str, relpath: str, source: Path | None, target: Path | None,
           *, required: bool, sqlite: bool = False) -> dict:
    if source is None or not source.exists():
        return {
            "role": role, "path": relpath, "required": required,
            "present": False, "size": 0, "sha256": None,
        }
    if not _regular_file(source):
        raise BackupRestoreError(f"{role} source is not a regular file")
    if sqlite:
        _sqlite_backup(source, target)
    else:
        _copy_file(source, target)
    return {
        "role": role, "path": relpath, "required": required,
        "present": True, "size": target.stat().st_size, "sha256": _sha256(target),
    }


def _safe_manifest_path(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value:
        raise BackupRestoreError("manifest payload path is empty or invalid")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise BackupRestoreError("manifest contains an unsafe payload path")
    if path.parts[0] != "payload":
        raise BackupRestoreError("manifest payload must be inside payload/")
    return path


def backup_state(
    repository_root: str | os.PathLike[str],
    destination: str | os.PathLike[str],
    *,
    quiescence_attested: bool,
    model_path: str | os.PathLike[str] | None = None,
    environ: Mapping[str, str] | None = None,
    include_ppo: bool = False,
    process_listing: Callable[[], list[str]] | None = None,
    source_commit: str = "unknown",
) -> dict:
    """Create a new backup directory; never overwrite an existing destination."""
    if quiescence_attested is not True:
        raise BackupRestoreError("explicit operator quiescence attestation is required")
    _check_quiescence(process_listing)
    root = Path(repository_root).absolute()
    if not root.is_dir():
        raise BackupRestoreError("repository_root must be an existing directory")
    env = os.environ if environ is None else environ
    broker_override = env.get("STMAA_BROKER_STATE_FILE")
    broker_source = Path(broker_override).expanduser() if broker_override else (
        root / "logs" / "execution" / "broker_state.json"
    )
    if not broker_source.is_absolute():
        broker_source = root / broker_source
    # Custom paths are accepted only when they remain under the approved root.
    broker_source = Path(os.path.abspath(broker_source))
    sqlite_source = root / "logs" / "stmaa.db"
    monitoring_source = root / "logs" / "hub_state.json"

    ppo_base = None
    if include_ppo:
        if model_path is not None:
            raw = os.fspath(model_path)
            if not raw.strip():
                raise BackupRestoreError("explicit PPO model_path must not be empty")
        elif "STMAA_MODEL_PATH" in env:
            raw = env["STMAA_MODEL_PATH"]
            if not isinstance(raw, str) or not raw.strip():
                raise BackupRestoreError("STMAA_MODEL_PATH must not be empty")
        else:
            raw = "models/ppo_trading_model.zip"
        ppo_base = Path(raw).expanduser()
        if not ppo_base.is_absolute():
            ppo_base = root / ppo_base
        ppo_base = Path(os.path.abspath(ppo_base))
        try:
            ppo_base.relative_to(root)
        except ValueError as exc:
            raise BackupRestoreError("PPO model path must remain inside repository_root") from exc

    for source in (broker_source, sqlite_source, monitoring_source):
        _assert_no_symlink_components(source, root)
    if ppo_base is not None:
        _assert_no_symlink_components(Path(str(ppo_base) + ".metadata.json"), root)

    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise BackupRestoreError("backup destination must not already exist")
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{dest.name}.staging-", dir=dest.parent))
    try:
        (staging / "payload").mkdir()
        entries = []
        broker_rel = "payload/logs/execution/broker_state.json"
        broker_target = staging / broker_rel
        if broker_source.exists():
            broker = _json_object(broker_source, "broker state")
            _validate_broker_state(broker)
        entries.append(_entry("broker_state", broker_rel, broker_source, broker_target,
                              required=broker_source.exists()))

        sqlite_rel = "payload/logs/stmaa.db"
        entries.append(_entry("sqlite_audit_db", sqlite_rel, sqlite_source,
                              staging / sqlite_rel, required=sqlite_source.exists(), sqlite=True))

        monitor_rel = "payload/logs/hub_state.json"
        if monitoring_source.exists():
            _json_object(monitoring_source, "monitoring snapshot")
        entries.append(_entry("monitoring_snapshot", monitor_rel, monitoring_source,
                              staging / monitor_rel, required=False))

        if include_ppo:
            manifest_source = Path(str(ppo_base) + ".metadata.json")
            if not _regular_file(manifest_source):
                raise BackupRestoreError("configured PPO runtime manifest is missing")
            ppo_manifest = _json_object(manifest_source, "PPO runtime manifest")
            digest = ppo_manifest.get("model_sha256")
            artifact_name = ppo_manifest.get("artifact_file")
            if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
                raise BackupRestoreError("PPO manifest model_sha256 is invalid")
            if (not isinstance(artifact_name, str) or Path(artifact_name).name != artifact_name
                    or chr(92) in artifact_name or artifact_name in ("", ".", "..")):
                raise BackupRestoreError("PPO manifest artifact_file is unsafe")
            if (type(ppo_manifest.get("contract_version")) is not int
                    or ppo_manifest.get("contract_version") != 7
                    or ppo_manifest.get("observation_contract") != "dimensionless_ohlc_features_v1"
                    or type(ppo_manifest.get("state_dim")) is not int
                    or ppo_manifest["state_dim"] <= 0):
                raise BackupRestoreError("PPO manifest contract fields are unsupported")
            expected_name = f"{ppo_base.stem}.{digest}{ppo_base.suffix}"
            if artifact_name != expected_name:
                raise BackupRestoreError("PPO artifact filename does not match its content digest")
            artifact_source = ppo_base.parent / artifact_name
            _assert_no_symlink_components(artifact_source, root)
            if not _regular_file(artifact_source) or _sha256(artifact_source) != digest:
                raise BackupRestoreError("PPO active generation is missing or digest-mismatched")
            manifest_rel = f"payload/models/{ppo_base.name}.metadata.json"
            artifact_rel = f"payload/models/{artifact_name}"
            entries.append(_entry("ppo_runtime_manifest", manifest_rel, manifest_source,
                                  staging / manifest_rel, required=True))
            entries.append(_entry("ppo_active_generation", artifact_rel, artifact_source,
                                  staging / artifact_rel, required=True))

        manifest = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_commit": source_commit if isinstance(source_commit, str) else "unknown",
            "quiescence": {"status": "operator_attested", "attested": True,
                           "attested_at_utc": datetime.now(timezone.utc).isoformat()},
            "entries": entries,
        }
        manifest_path = staging / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
        os.chmod(manifest_path, 0o600)
        os.replace(staging, dest)
        return manifest
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _validate_manifest(backup: Path) -> tuple[dict, dict[str, Path]]:
    manifest_path = backup / "manifest.json"
    if not _regular_file(manifest_path):
        raise BackupRestoreError("backup manifest is missing or unsafe")
    manifest = _json_object(manifest_path, "backup manifest")
    if manifest.get("format") != FORMAT or type(manifest.get("format_version")) is not int \
            or manifest.get("format_version") != FORMAT_VERSION:
        raise BackupRestoreError("backup format/version is unsupported")
    quiescence = manifest.get("quiescence")
    if not isinstance(quiescence, dict) or quiescence.get("status") != "operator_attested" \
            or quiescence.get("attested") is not True:
        raise BackupRestoreError("backup lacks operator quiescence attestation")
    try:
        created = datetime.fromisoformat(manifest["created_at_utc"].replace("Z", "+00:00"))
        attested = datetime.fromisoformat(quiescence["attested_at_utc"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError) as exc:
        raise BackupRestoreError("manifest timestamps are invalid") from exc
    if created.tzinfo is None or created.utcoffset() is None or attested.tzinfo is None or attested.utcoffset() is None:
        raise BackupRestoreError("manifest timestamps must be timezone-aware")
    if not isinstance(manifest.get("source_commit"), str):
        raise BackupRestoreError("manifest source_commit must be a string")
    if not backup.is_dir() or backup.is_symlink() or {p.name for p in backup.iterdir()} != {"manifest.json", "payload"}:
        raise BackupRestoreError("backup root contains missing or unlisted entries")
    if not (backup / "payload").is_dir() or (backup / "payload").is_symlink():
        raise BackupRestoreError("backup payload directory is missing or unsafe")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise BackupRestoreError("manifest entries must be a list")
    roles, paths, payloads = set(), set(), {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise BackupRestoreError("manifest entry must be an object")
        role, relpath = entry.get("role"), entry.get("path")
        if not isinstance(role, str) or role in roles:
            raise BackupRestoreError("manifest contains duplicate or invalid roles")
        safe = _safe_manifest_path(relpath)
        if relpath in paths:
            raise BackupRestoreError("manifest contains duplicate payload paths")
        allowed_roles = {"broker_state", "sqlite_audit_db", "monitoring_snapshot",
                         "ppo_runtime_manifest", "ppo_active_generation"}
        if role not in allowed_roles:
            raise BackupRestoreError(f"unknown backup role: {role}")
        expected_paths = {
            "broker_state": "payload/logs/execution/broker_state.json",
            "sqlite_audit_db": "payload/logs/stmaa.db",
            "monitoring_snapshot": "payload/logs/hub_state.json",
        }
        if role in expected_paths and relpath != expected_paths[role]:
            raise BackupRestoreError(f"unexpected payload path for role: {role}")
        if role == "ppo_runtime_manifest" and (
            len(safe.parts) != 3 or safe.parts[1] != "models"
            or not safe.parts[2].endswith(".metadata.json")
        ):
            raise BackupRestoreError("PPO manifest payload path is unsafe")
        if role == "ppo_active_generation" and (len(safe.parts) != 3 or safe.parts[1] != "models"):
            raise BackupRestoreError("PPO generation payload path is unsafe")
        roles.add(role)
        paths.add(relpath)
        if type(entry.get("required")) is not bool:
            raise BackupRestoreError("manifest required flag must be boolean")
        present = entry.get("present")
        if type(present) is not bool:
            raise BackupRestoreError("manifest present flag must be boolean")
        if present and role in {"broker_state", "sqlite_audit_db", "ppo_runtime_manifest", "ppo_active_generation"} and entry.get("required") is not True:
            raise BackupRestoreError(f"present required role is not marked required: {role}")
        if not present:
            if entry.get("required") is True:
                raise BackupRestoreError(f"required backup role is absent: {role}")
            if entry.get("sha256") is not None or entry.get("size") != 0:
                raise BackupRestoreError("absent manifest entries must have zero size and no hash")
            continue
        size, digest = entry.get("size"), entry.get("sha256")
        if type(size) is not int or size < 0 or not isinstance(digest, str) \
                or not _SHA256.fullmatch(digest):
            raise BackupRestoreError("manifest size or SHA-256 is invalid")
        path = backup.joinpath(*safe.parts)
        _assert_no_symlink_components(path, backup)
        if not _regular_file(path) or path.stat().st_size != size or _sha256(path) != digest:
            raise BackupRestoreError(f"payload validation failed for role: {role}")
        payloads[role] = path
    if not {"broker_state", "sqlite_audit_db", "monitoring_snapshot"}.issubset(roles):
        raise BackupRestoreError("manifest is missing a required logical role entry")
    if ("ppo_runtime_manifest" in roles) != ("ppo_active_generation" in roles):
        raise BackupRestoreError("PPO manifest and active-generation entries must appear together")
    payload_root = backup / "payload"
    actual = set()
    if payload_root.exists():
        for path in payload_root.rglob("*"):
            if path.is_symlink():
                raise BackupRestoreError("backup payload contains a symlink")
            if path.is_file():
                actual.add(path.relative_to(backup).as_posix())
    if actual != {p for p in paths if any(e.get("role") in payloads and e.get("path") == p
                                           for e in entries)}:
        raise BackupRestoreError("backup contains unlisted files or missing payloads")
    return manifest, payloads


def restore_backup(
    backup_directory: str | os.PathLike[str],
    destination: str | os.PathLike[str],
) -> dict:
    """Validate everything, stage a restore, then publish by directory rename."""
    backup = Path(backup_directory).absolute()
    dest = Path(destination).absolute()
    manifest, payloads = _validate_manifest(backup)
    if dest.is_symlink() or (dest.exists() and (not dest.is_dir() or any(dest.iterdir()))):
        raise BackupRestoreError("restore destination must be absent or an empty directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{dest.name}.restore-", dir=dest.parent))
    restored = []
    absent = []
    try:
        entries = {item["role"]: item for item in manifest["entries"]}
        mapping = {
            "broker_state": "logs/execution/broker_state.json",
            "sqlite_audit_db": "logs/stmaa.db",
            "monitoring_snapshot": "logs/hub_state.json",
        }
        ppo_manifest_entry = entries.get("ppo_runtime_manifest")
        if ppo_manifest_entry is not None:
            mapping["ppo_runtime_manifest"] = (
                f"models/{Path(ppo_manifest_entry['path']).name}"
            )
        for role, entry in entries.items():
            if not entry["present"]:
                absent.append(role)
                continue
            if role == "ppo_active_generation":
                target_rel = f"models/{Path(entry['path']).name}"
            elif role in mapping:
                target_rel = mapping[role]
            else:
                raise BackupRestoreError(f"unknown backup role: {role}")
            target = staging / target_rel
            _copy_file(payloads[role], target)
            if role == "broker_state":
                _validate_broker_state(_json_object(target, "restored broker state"))
            elif role == "sqlite_audit_db":
                _sqlite_validate(target)
            elif role == "monitoring_snapshot":
                _json_object(target, "restored monitoring snapshot")
            restored.append(role)

        if "ppo_runtime_manifest" in payloads or "ppo_active_generation" in payloads:
            if not {"ppo_runtime_manifest", "ppo_active_generation"}.issubset(payloads):
                raise BackupRestoreError("PPO manifest and active generation must be restored together")
            ppo_manifest_path = staging / mapping["ppo_runtime_manifest"]
            ppo_manifest = _json_object(ppo_manifest_path, "restored PPO manifest")
            digest = ppo_manifest.get("model_sha256")
            artifact_name = ppo_manifest.get("artifact_file")
            if (
                not isinstance(digest, str)
                or not _SHA256.fullmatch(digest)
                or not isinstance(artifact_name, str)
                or Path(artifact_name).name != artifact_name
                or "/" in artifact_name
                or chr(92) in artifact_name
            ):
                raise BackupRestoreError("restored PPO manifest reference is invalid")
            if (type(ppo_manifest.get("contract_version")) is not int
                    or ppo_manifest.get("contract_version") != 7
                    or ppo_manifest.get("observation_contract") != "dimensionless_ohlc_features_v1"
                    or type(ppo_manifest.get("state_dim")) is not int
                    or ppo_manifest["state_dim"] <= 0):
                raise BackupRestoreError("restored PPO manifest contract fields are unsupported")
            base_name = Path(mapping["ppo_runtime_manifest"]).name.removesuffix(".metadata.json")
            base_path = Path(base_name)
            expected_name = f"{base_path.stem}.{digest}{base_path.suffix}"
            if artifact_name != expected_name:
                raise BackupRestoreError("restored PPO artifact filename does not match its digest")
            generation_entry = entries["ppo_active_generation"]
            if Path(generation_entry["path"]).name != artifact_name:
                raise BackupRestoreError("PPO payload generation does not match manifest reference")
            artifact = staging / "models" / artifact_name
            if not artifact.is_file() or _sha256(artifact) != digest:
                raise BackupRestoreError("restored PPO generation does not match manifest digest")

        if dest.exists():
            dest.rmdir()
        os.replace(staging, dest)
        return {
            "backup": backup.name,
            "destination": str(dest),
            "restored_roles": sorted(restored),
            "absent_optional_roles": sorted(absent),
            "validation": "passed",
        }
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
