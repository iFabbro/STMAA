"""Immutable raw snapshots, canonical artifacts and reproducible manifests."""

import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from .alignment import InstrumentCoverage
from .calendar import nyse_calendar_metadata
from .models import BarRecord, CorporateAction
from .provider import CorporateActionsRequest, DailyBarsRequest, RawProviderPayload
from .validation import validate_bar_batch, validate_corporate_action

PROVENANCE_SCHEMA_VERSION = 2
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REVISION_RE = re.compile(r"^[0-9a-f]{40,64}$")
_ARTIFACT_FIELDS = {"path", "sha256", "size_bytes", "row_count"}


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("JSON object keys must be strings")
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize JSON deterministically and reject non-standard numeric values."""
    return json.dumps(
        _jsonable(value),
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


def _validate_artifact_metadata(
    metadata: dict[str, Any], field: str, *, allow_unknown_rows: bool = False
) -> None:
    if not isinstance(metadata, dict) or set(metadata) != _ARTIFACT_FIELDS:
        raise ValueError(f"{field} metadata has an invalid shape")
    path = metadata["path"]
    if not isinstance(path, str) or not path:
        raise ValueError(f"{field}.path must be non-empty")
    relative = PurePosixPath(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"{field}.path must be a safe relative path")
    if not isinstance(metadata["sha256"], str) or not _SHA256_RE.fullmatch(
        metadata["sha256"]
    ):
        raise ValueError(f"{field}.sha256 must be a lowercase SHA-256 digest")
    for key in ("size_bytes", "row_count"):
        value = metadata[key]
        if key == "row_count" and allow_unknown_rows and value == "UNKNOWN":
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{field}.{key} must be a non-negative integer")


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
        "row_count": "UNKNOWN",
    }


def persist_canonical_artifact(
    data_dir: Path,
    kind: str,
    records: Sequence[BarRecord] | Sequence[CorporateAction],
) -> dict[str, Any]:
    """Persist validated canonical records as deterministic content-addressed JSONL."""
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        raise ValueError("canonical records must be a sequence")
    if kind == "daily_bars":
        if not records:
            raise ValueError("daily_bars artifact must contain at least one bar")
        if any(not isinstance(record, BarRecord) for record in records):
            raise ValueError("daily_bars artifact requires BarRecord entries")
        validate_bar_batch(records)
        ordered = list(records)
    elif kind == "corporate_actions":
        if any(not isinstance(record, CorporateAction) for record in records):
            raise ValueError("corporate_actions artifact requires CorporateAction entries")
        for record in records:
            validate_corporate_action(record)
        ordered = sorted(
            records,
            key=lambda item: (
                item.instrument_id, item.effective_at_utc, item.event_type,
                item.source_sha256,
            ),
        )
    else:
        raise ValueError("unsupported canonical artifact kind")

    payload = b"".join(canonical_json_bytes(record) + b"\n" for record in ordered)
    digest = sha256_bytes(payload)
    relative_path = Path("canonical") / f"{kind}-{digest}.jsonl"
    _write_immutable(Path(data_dir) / relative_path, payload)
    return {
        "path": relative_path.as_posix(),
        "sha256": digest,
        "size_bytes": len(payload),
        "row_count": len(ordered),
    }


def _request_data(
    request: DailyBarsRequest | CorporateActionsRequest,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "kind": (
            "daily_bars" if isinstance(request, DailyBarsRequest)
            else "corporate_actions"
        ),
        "symbols": list(request.symbols),
        "start_date_inclusive": request.start_date.isoformat(),
        "end_date_exclusive": request.end_date_exclusive.isoformat(),
        "feed": request.feed,
    }
    if isinstance(request, DailyBarsRequest):
        data.update({"timeframe": request.timeframe, "adjustment": request.adjustment})
    return data


def _validate_calendar_metadata(metadata: dict[str, str]) -> dict[str, str]:
    required = {
        "calendar_id", "calendar_provider", "calendar_provider_version",
        "exchange_timezone", "calendar_timezone_database_version",
        "zoneinfo_timezone_database_version",
    }
    if not isinstance(metadata, dict) or set(metadata) != required:
        raise ValueError("calendar metadata has an invalid shape")
    if any(not isinstance(value, str) or not value.strip() for value in metadata.values()):
        raise ValueError("calendar metadata values must be non-empty strings")
    return dict(metadata)


def build_data_manifest(
    request: DailyBarsRequest,
    response: RawProviderPayload,
    raw_snapshot: dict[str, Any],
    *,
    contract_version: str,
    source_revision: str,
    canonical_artifact: dict[str, Any],
    calendar_metadata: dict[str, str] | None = None,
    corporate_actions: tuple[
        CorporateActionsRequest,
        RawProviderPayload,
        dict[str, Any],
        dict[str, Any] | None,
    ] | None = None,
    transformation_version: str = "1.0.0",
    transformation_parameters: dict[str, Any] | None = None,
    universe_metadata: dict[str, Any] | None = None,
    instrument_coverage: Sequence[InstrumentCoverage] | None = None,
) -> dict[str, Any]:
    """Bind source requests, raw/canonical artifacts, actions and runtime versions."""
    if not isinstance(request, DailyBarsRequest):
        raise ValueError("request must be a DailyBarsRequest")
    if not isinstance(response, RawProviderPayload):
        raise ValueError("response must be a RawProviderPayload")
    if request.feed != response.feed:
        raise ValueError("request and response feed do not match")
    if not isinstance(contract_version, str) or not contract_version.strip():
        raise ValueError("contract_version must be non-empty")
    if not isinstance(source_revision, str) or not _REVISION_RE.fullmatch(source_revision):
        raise ValueError("source_revision must be a 40- or 64-character git revision")
    if not isinstance(transformation_version, str) or not transformation_version.strip():
        raise ValueError("transformation_version must be non-empty")
    _validate_artifact_metadata(
        raw_snapshot, "raw_snapshot", allow_unknown_rows=True
    )
    if raw_snapshot != {
        "path": f"raw/{response.sha256}.bin",
        "sha256": response.sha256,
        "size_bytes": response.byte_length,
        "row_count": "UNKNOWN",
    }:
        raise ValueError("raw_snapshot metadata does not match response")
    _validate_artifact_metadata(canonical_artifact, "canonical_artifact")
    if canonical_artifact["path"] != (
        f"canonical/daily_bars-{canonical_artifact['sha256']}.jsonl"
    ):
        raise ValueError("canonical_artifact path must bind its SHA-256 digest")
    calendar = _validate_calendar_metadata(
        nyse_calendar_metadata() if calendar_metadata is None else calendar_metadata
    )

    corporate_actions_data: dict[str, Any]
    if corporate_actions is None:
        corporate_actions_data = {
            "status": "UNKNOWN",
            "raw_snapshot": "UNKNOWN",
            "canonical_artifact": "UNKNOWN",
        }
    else:
        action_request, action_response, action_raw, action_canonical = corporate_actions
        if not isinstance(action_request, CorporateActionsRequest):
            raise ValueError("corporate actions request has an invalid type")
        if not isinstance(action_response, RawProviderPayload):
            raise ValueError("corporate actions response has an invalid type")
        if action_request.feed != action_response.feed:
            raise ValueError("corporate actions request and response feed do not match")
        _validate_artifact_metadata(
            action_raw, "corporate_actions.raw_snapshot", allow_unknown_rows=True
        )
        if action_raw != {
            "path": f"raw/{action_response.sha256}.bin",
            "sha256": action_response.sha256,
            "size_bytes": action_response.byte_length,
            "row_count": "UNKNOWN",
        }:
            raise ValueError("corporate actions raw snapshot does not match response")
        if action_canonical is not None:
            _validate_artifact_metadata(
                action_canonical, "corporate_actions.canonical_artifact"
            )
            if action_canonical["path"] != (
                f"canonical/corporate_actions-{action_canonical['sha256']}.jsonl"
            ):
                raise ValueError("corporate actions artifact path must bind its SHA-256 digest")
        corporate_actions_data = {
            "status": "CAPTURED",
            "request": _request_data(action_request),
            "provider": action_response.provider,
            "feed": action_response.feed,
            "adapter_version": action_response.adapter_version,
            "retrieved_at_utc": action_response.retrieved_at_utc.isoformat(),
            "raw_snapshot": action_raw,
            "canonical_artifact": action_canonical or "UNKNOWN",
        }

    if instrument_coverage is not None:
        if universe_metadata is not None:
            raise ValueError("provide instrument_coverage or universe_metadata, not both")
        if (
            not isinstance(instrument_coverage, Sequence)
            or not instrument_coverage
        ):
            raise ValueError("instrument_coverage must be a non-empty sequence")
        if any(not isinstance(item, InstrumentCoverage) for item in instrument_coverage):
            raise ValueError("instrument_coverage entries have an invalid type")
        identifiers = [item.instrument_id for item in instrument_coverage]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("instrument_coverage contains duplicate instruments")
        ordered_coverage = sorted(
            instrument_coverage, key=lambda item: item.instrument_id
        )
        universe_metadata = {
            "point_in_time_membership": "CAPTURED",
            "effective_date_sources": sorted(
                {item.source for item in ordered_coverage}
            ),
            "coverage": [
                {
                    "instrument_id": item.instrument_id,
                    "active_from": item.active_from.isoformat(),
                    "active_through": (
                        item.active_through.isoformat()
                        if item.active_through is not None else None
                    ),
                    "source": item.source,
                    "source_sha256": item.source_sha256,
                }
                for item in ordered_coverage
            ],
        }
    elif universe_metadata is None:
        universe_metadata = {
            "point_in_time_membership": "UNKNOWN",
            "effective_date_source": "UNKNOWN",
        }
    if not isinstance(universe_metadata, dict):
        raise ValueError("universe_metadata must be a dictionary")
    if transformation_parameters is None:
        transformation_parameters = {}
    if not isinstance(transformation_parameters, dict):
        raise ValueError("transformation_parameters must be a dictionary")

    body = {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "contract_version": contract_version,
        "source_revision": source_revision,
        "request": _request_data(request),
        "provider": response.provider,
        "feed": response.feed,
        "adapter_version": response.adapter_version,
        "retrieved_at_utc": response.retrieved_at_utc.isoformat(),
        "raw_snapshot": raw_snapshot,
        "canonical_artifact": canonical_artifact,
        "corporate_actions": corporate_actions_data,
        "instrument_universe": universe_metadata,
        "calendar": calendar,
        "transformation": {
            "version": transformation_version,
            "parameters": transformation_parameters,
        },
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
