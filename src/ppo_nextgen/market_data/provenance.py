"""Immutable raw snapshots and deterministic manifests for PPO NextGen."""

import hashlib
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .provider import CorporateActionsRequest, DailyBarsRequest, RawProviderPayload

PROVENANCE_SCHEMA_VERSION = 1


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize JSON deterministically and reject non-standard numeric values."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_immutable(path: Path, payload: bytes) -> None:
    """Create a content-addressed file without replacing existing content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    expected = sha256_bytes(payload)
    if path.is_symlink():
        raise RuntimeError("Refusing symlink provenance artifact")
    if path.exists():
        if not path.is_file() or sha256_bytes(path.read_bytes()) != expected:
            raise RuntimeError("Existing provenance artifact is corrupt")
        return
    try:
        with path.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("Conflicting provenance artifact path") from exc
        if sha256_bytes(path.read_bytes()) != expected:
            raise RuntimeError("Existing provenance artifact is corrupt") from exc


def persist_raw_snapshot(
    data_dir: Path, response: RawProviderPayload
) -> dict[str, Any]:
    """Persist exact provider response bytes under their SHA-256 identity."""
    if not isinstance(response, RawProviderPayload):
        raise ValueError("response must be a RawProviderPayload")
    relative_path = Path("raw") / f"{response.sha256}.bin"
    _write_immutable(Path(data_dir) / relative_path, response.payload)
    return {
        "path": relative_path.as_posix(),
        "sha256": response.sha256,
        "size_bytes": response.byte_length,
    }


def build_data_manifest(
    request: DailyBarsRequest | CorporateActionsRequest,
    response: RawProviderPayload,
    raw_snapshot: dict[str, Any],
    *,
    contract_version: str,
    source_revision: str,
) -> dict[str, Any]:
    """Build a reproducible manifest binding request, adapter and raw snapshot."""
    if not isinstance(request, (DailyBarsRequest, CorporateActionsRequest)):
        raise ValueError("request must be a supported market-data request")
    if not isinstance(response, RawProviderPayload):
        raise ValueError("response must be a RawProviderPayload")
    if request.feed != response.feed:
        raise ValueError("request and response feed do not match")
    if not isinstance(contract_version, str) or not contract_version.strip():
        raise ValueError("contract_version must be non-empty")
    if not isinstance(source_revision, str) or not source_revision.strip():
        raise ValueError("source_revision must be non-empty")
    if raw_snapshot != {
        "path": f"raw/{response.sha256}.bin",
        "sha256": response.sha256,
        "size_bytes": response.byte_length,
    }:
        raise ValueError("raw_snapshot metadata does not match response")

    request_data: dict[str, Any] = {
        "kind": "daily_bars" if isinstance(request, DailyBarsRequest) else "corporate_actions",
        "symbols": list(request.symbols),
        "start_date_inclusive": request.start_date.isoformat(),
        "end_date_exclusive": request.end_date_exclusive.isoformat(),
        "feed": request.feed,
    }
    if isinstance(request, DailyBarsRequest):
        request_data.update(
            {"timeframe": request.timeframe, "adjustment": request.adjustment}
        )

    body = {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "contract_version": contract_version,
        "source_revision": source_revision,
        "request": request_data,
        "provider": response.provider,
        "feed": response.feed,
        "adapter_version": response.adapter_version,
        "retrieved_at_utc": response.retrieved_at_utc.isoformat(),
        "raw": raw_snapshot,
    }
    manifest_sha = sha256_bytes(canonical_json_bytes(body))
    return {**body, "manifest_sha256": manifest_sha}


def persist_data_manifest(data_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Persist a self-identifying manifest immutably and return its relative path."""
    if not isinstance(manifest, dict) or not isinstance(
        manifest.get("manifest_sha256"), str
    ):
        raise ValueError("manifest must include manifest_sha256")
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    expected = sha256_bytes(canonical_json_bytes(body))
    if manifest["manifest_sha256"] != expected:
        raise ValueError("manifest_sha256 does not match manifest content")
    relative_path = Path("manifests") / f"{expected}.json"
    _write_immutable(Path(data_dir) / relative_path, canonical_json_bytes(manifest) + b"\n")
    return {**manifest, "manifest_path": relative_path.as_posix()}
