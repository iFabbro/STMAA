#!/usr/bin/env python3
"""Package and install integrity-checked STMAA PPO release artifacts.

The distribution manifest is deliberately separate from the runtime manifest
written by PPOAgent. No model or runtime metadata is committed to Git.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import hmac
import json
import os
import re
import stat
import tempfile
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any

DEFAULT_MODEL_BASE = "ppo_trading_model.zip"
MAX_MANIFEST_BYTES = 256 * 1024
MAX_METADATA_BYTES = 2 * 1024 * 1024
MAX_MODEL_BYTES = 2 * 1024 * 1024 * 1024
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class DistributionError(RuntimeError):
    """Raised when a distribution package cannot be trusted or installed."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_regular(path: Path, limit: int) -> bytes:
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise DistributionError("O_NOFOLLOW is required for safe artifact access")
    try:
        fd = os.open(path, os.O_RDONLY | nofollow | getattr(os, "O_CLOEXEC", 0))
    except OSError as exc:
        raise DistributionError(f"Cannot safely open {path}: {exc}") from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise DistributionError(f"Not a regular file: {path}")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise DistributionError(f"File exceeds size limit: {path}")
        return data
    finally:
        if fd >= 0:
            os.close(fd)


def _safe_filename(value: Any) -> str:
    if not isinstance(value, str) or not SAFE_NAME_RE.fullmatch(value):
        raise DistributionError("Invalid asset filename in distribution manifest")
    if value in {".", ".."}:
        raise DistributionError("Invalid asset filename in distribution manifest")
    return value


def _validate_distribution_manifest(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "schema_version", "release_tag", "model", "runtime_manifest"
    }:
        raise DistributionError("Invalid distribution manifest structure")
    if value["schema_version"] != 1:
        raise DistributionError("Unsupported distribution manifest schema")
    tag = value["release_tag"]
    if not isinstance(tag, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", tag):
        raise DistributionError("Invalid release_tag")
    for key, max_size in (("model", MAX_MODEL_BYTES), ("runtime_manifest", MAX_METADATA_BYTES)):
        item = value[key]
        if not isinstance(item, dict) or set(item) != {"filename", "sha256", "size_bytes"}:
            raise DistributionError(f"Invalid {key} asset declaration")
        _safe_filename(item["filename"])
        if not isinstance(item["sha256"], str) or not SHA256_RE.fullmatch(item["sha256"]):
            raise DistributionError(f"Invalid {key} SHA-256")
        size = item["size_bytes"]
        if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= max_size:
            raise DistributionError(f"Invalid {key} size_bytes")
    model = value["model"]
    metadata = value["runtime_manifest"]
    if metadata["filename"] != "ppo_trading_model.zip.metadata.json":
        raise DistributionError("Unexpected runtime manifest filename")
    expected = f"ppo_trading_model.{model['sha256']}.zip"
    if model["filename"] != expected:
        raise DistributionError("Model filename is not content-addressed")
    return value


class _GitHubRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject redirects away from GitHub's HTTPS release asset hosts."""

    allowed_hosts = {
        "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"
    }

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlparse(newurl)
        if (
            target.scheme != "https"
            or target.hostname not in self.allowed_hosts
            or target.port not in (None, 443)
        ):
            raise DistributionError("Release asset redirected outside trusted GitHub HTTPS hosts")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str, limit: int) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"
    }:
        raise DistributionError("Release assets must be served by GitHub over HTTPS")
    if parsed.port not in (None, 443):
        raise DistributionError("Unexpected release asset port")
    request = urllib.request.Request(url, headers={"User-Agent": "STMAA-PPO-installer/1"})
    opener = urllib.request.build_opener(_GitHubRedirectHandler())
    try:
        with opener.open(request, timeout=30) as response:
            final = urllib.parse.urlparse(response.geturl())
            if final.scheme != "https" or final.hostname not in {
                "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"
            }:
                raise DistributionError("Unexpected release asset redirect")
            declared = response.headers.get("Content-Length")
            if declared and int(declared) > limit:
                raise DistributionError("Downloaded asset exceeds size limit")
            payload = response.read(limit + 1)
    except DistributionError:
        raise
    except Exception as exc:
        raise DistributionError(f"Download failed: {exc}") from exc
    if len(payload) > limit:
        raise DistributionError("Downloaded asset exceeds size limit")
    return payload


def _fsync_directory(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        _fsync_directory(path.parent)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def _artifact_lock(model_path: Path, timeout_seconds: float = 30.0):
    """Use PPOAgent's lock path, timeout, and non-blocking advisory-lock protocol."""
    lock_path = model_path.parent.resolve() / f".{model_path.name}.artifact.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise DistributionError("O_NOFOLLOW is required for artifact locking")
    flags = os.O_CREAT | os.O_RDWR | os.O_APPEND | nofollow
    flags |= getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(lock_path, flags, 0o600)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("Artifact lock must be a regular file")
        lock_file = os.fdopen(fd, "a+", encoding="utf-8")
    except OSError as exc:
        if "fd" in locals():
            os.close(fd)
        raise DistributionError("Unable to open PPO artifact lock") from exc
    with lock_file:
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as exc:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise DistributionError("Timed out acquiring PPO artifact lock") from exc
                time.sleep(min(0.05, remaining))
            except OSError as exc:
                raise DistributionError("Unable to acquire PPO artifact lock") from exc
        try:
            yield
        finally:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            except OSError as exc:
                raise DistributionError("Unable to release PPO artifact lock") from exc


def package_release(model_path: Path, metadata_path: Path, release_tag: str, output_dir: Path) -> Path:
    """Create local release assets from an existing validated runtime pair."""
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", release_tag):
        raise DistributionError("Invalid release tag")
    model = _read_regular(model_path, MAX_MODEL_BYTES)
    metadata = _read_regular(metadata_path, MAX_METADATA_BYTES)
    digest = _sha256(model)
    try:
        runtime = json.loads(metadata)
    if not isinstance(runtime, dict):
        raise DistributionError("Runtime metadata must be a JSON object")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DistributionError("Runtime metadata is not valid JSON") from exc
    expected_name = f"ppo_trading_model.{digest}.zip"
    if runtime.get("model_sha256") != digest or runtime.get("artifact_file") != expected_name:
        raise DistributionError("Runtime metadata does not identify the supplied model bytes")
    if model_path.name != expected_name:
        raise DistributionError(f"Model file must be named {expected_name}")
    if metadata_path.name != "ppo_trading_model.zip.metadata.json":
        raise DistributionError("Unexpected runtime metadata filename")

    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise DistributionError("Release output directory must be empty")
    model_name = expected_name
    metadata_name = metadata_path.name
    _atomic_write(output_dir / model_name, model)
    _atomic_write(output_dir / metadata_name, metadata)
    manifest = {
        "schema_version": 1,
        "release_tag": release_tag,
        "model": {"filename": model_name, "sha256": digest, "size_bytes": len(model)},
        "runtime_manifest": {
            "filename": metadata_name,
            "sha256": _sha256(metadata),
            "size_bytes": len(metadata),
        },
    }
    manifest_path = output_dir / "ppo-distribution-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest_path


def install_release(manifest_url: str, models_dir: Path) -> Path:
    """Verify all release bytes before atomically switching the active runtime manifest."""
    parsed = urllib.parse.urlparse(manifest_url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise DistributionError("Manifest URL must be a GitHub HTTPS release URL")
    manifest_bytes = _download(manifest_url, MAX_MANIFEST_BYTES)
    try:
        distribution = _validate_distribution_manifest(json.loads(manifest_bytes))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DistributionError("Distribution manifest is not valid JSON") from exc
    expected_suffix = f"/releases/download/{distribution['release_tag']}/ppo-distribution-manifest.json"
    if not urllib.parse.urlparse(manifest_url).path.endswith(expected_suffix):
        raise DistributionError("Manifest URL must identify the matching GitHub Release tag")
    base_url = manifest_url.rsplit("/", 1)[0] + "/"
    model_info = distribution["model"]
    metadata_info = distribution["runtime_manifest"]
    model_bytes = _download(urllib.parse.urljoin(base_url, model_info["filename"]), MAX_MODEL_BYTES)
    metadata_bytes = _download(urllib.parse.urljoin(base_url, metadata_info["filename"]), MAX_METADATA_BYTES)

    for label, payload, info in (
        ("model", model_bytes, model_info), ("runtime manifest", metadata_bytes, metadata_info)
    ):
        if len(payload) != info["size_bytes"] or not hmac.compare_digest(_sha256(payload), info["sha256"]):
            raise DistributionError(f"{label} size or SHA-256 mismatch")

    try:
        runtime = json.loads(metadata_bytes)
    if not isinstance(runtime, dict):
        raise DistributionError("Downloaded runtime manifest must be a JSON object")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DistributionError("Downloaded runtime manifest is not valid JSON") from exc
    if runtime.get("model_sha256") != model_info["sha256"]:
        raise DistributionError("Runtime manifest model_sha256 does not match release model")
    if runtime.get("artifact_file") != model_info["filename"]:
        raise DistributionError("Runtime manifest artifact_file does not match release model")

    models_dir.mkdir(parents=True, exist_ok=True)
    model_path = models_dir / DEFAULT_MODEL_BASE
    generation_path = models_dir / model_info["filename"]
    active_manifest = models_dir / "ppo_trading_model.zip.metadata.json"
    with _artifact_lock(model_path):
        if generation_path.exists() or generation_path.is_symlink():
            existing = _read_regular(generation_path, MAX_MODEL_BYTES)
            if not hmac.compare_digest(_sha256(existing), model_info["sha256"]):
                raise DistributionError("Existing content-addressed generation is corrupt")
        else:
            _atomic_write(generation_path, model_bytes)

        previous = None
        if active_manifest.exists() or active_manifest.is_symlink():
            previous = _read_regular(active_manifest, MAX_METADATA_BYTES)
        try:
            _atomic_write(active_manifest, metadata_bytes)
        except Exception as publish_error:
            try:
                if previous is None:
                    active_manifest.unlink(missing_ok=True)
                    _fsync_directory(models_dir)
                else:
                    _atomic_write(active_manifest, previous)
            except Exception as rollback_error:
                raise DistributionError(
                    f"Manifest publication failed and rollback also failed: {rollback_error}"
                ) from publish_error
            raise DistributionError(f"Manifest publication failed; previous manifest restored: {publish_error}") from publish_error
    return generation_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("package", help="Build release assets from local PPO artifacts")
    package.add_argument("--model", type=Path, required=True)
    package.add_argument("--metadata", type=Path, required=True)
    package.add_argument("--tag", required=True)
    package.add_argument("--output", type=Path, required=True)
    install = commands.add_parser("install", help="Install assets from a GitHub Release")
    install.add_argument("--manifest-url", required=True)
    install.add_argument("--models-dir", type=Path, default=Path("models"))
    args = parser.parse_args()
    try:
        if args.command == "package":
            result = package_release(args.model, args.metadata, args.tag, args.output)
        else:
            result = install_release(args.manifest_url, args.models_dir)
    except (DistributionError, OSError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
