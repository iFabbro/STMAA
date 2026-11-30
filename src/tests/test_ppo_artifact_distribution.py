import hashlib
import json
from pathlib import Path

import pytest

from scripts import ppo_artifact_distribution as distribution


def _release_payloads():
    model = b"small-test-model-bytes"
    digest = hashlib.sha256(model).hexdigest()
    model_name = f"ppo_trading_model.{digest}.zip"
    metadata = json.dumps(
        {"model_sha256": digest, "artifact_file": model_name},
        sort_keys=True,
    ).encode()
    manifest = {
        "schema_version": 1,
        "release_tag": "ppo-v1.2.3",
        "model": {
            "filename": model_name,
            "sha256": digest,
            "size_bytes": len(model),
        },
        "runtime_manifest": {
            "filename": "ppo_trading_model.zip.metadata.json",
            "sha256": hashlib.sha256(metadata).hexdigest(),
            "size_bytes": len(metadata),
        },
    }
    return model, metadata, manifest


def test_distribution_manifest_rejects_non_content_addressed_filename():
    _, _, manifest = _release_payloads()
    manifest["model"]["filename"] = "ppo_trading_model.zip"
    with pytest.raises(distribution.DistributionError, match="content-addressed"):
        distribution._validate_distribution_manifest(manifest)


def test_package_release_builds_manifest_and_preserves_runtime_metadata(tmp_path):
    model, metadata, _ = _release_payloads()
    digest = hashlib.sha256(model).hexdigest()
    model_path = tmp_path / f"ppo_trading_model.{digest}.zip"
    metadata_path = tmp_path / "ppo_trading_model.zip.metadata.json"
    model_path.write_bytes(model)
    metadata_path.write_bytes(metadata)

    manifest_path = distribution.package_release(
        model_path, metadata_path, "ppo-v1.2.3", tmp_path / "release"
    )

    manifest = json.loads(manifest_path.read_text())
    assert manifest["model"]["sha256"] == digest
    assert manifest["runtime_manifest"]["sha256"] == hashlib.sha256(metadata).hexdigest()
    assert (manifest_path.parent / model_path.name).read_bytes() == model
    assert (manifest_path.parent / metadata_path.name).read_bytes() == metadata


def test_install_rejects_hash_mismatch_before_touching_models_dir(tmp_path, monkeypatch):
    model, metadata, manifest = _release_payloads()
    manifest_bytes = json.dumps(manifest).encode()
    downloads = {
        "https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/ppo-distribution-manifest.json": manifest_bytes,
        f"https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/{manifest['model']['filename']}": model + b"tampered",
        f"https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/{manifest['runtime_manifest']['filename']}": metadata,
    }
    monkeypatch.setattr(distribution, "_download", lambda url, limit: downloads[url])

    with pytest.raises(distribution.DistributionError, match="SHA-256 mismatch"):
        distribution.install_release(
            "https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/ppo-distribution-manifest.json",
            tmp_path / "models",
        )
    assert not (tmp_path / "models").exists()


def test_install_publishes_generation_then_active_manifest_atomically(tmp_path, monkeypatch):
    model, metadata, manifest = _release_payloads()
    base = "https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/"
    payloads = {
        base + "ppo-distribution-manifest.json": json.dumps(manifest).encode(),
        base + manifest["model"]["filename"]: model,
        base + manifest["runtime_manifest"]["filename"]: metadata,
    }
    monkeypatch.setattr(distribution, "_download", lambda url, limit: payloads[url])
    models = tmp_path / "models"

    result = distribution.install_release(base + "ppo-distribution-manifest.json", models)

    assert result.read_bytes() == model
    assert (models / "ppo_trading_model.zip.metadata.json").read_bytes() == metadata


def test_install_rolls_back_active_manifest_if_directory_sync_fails(tmp_path, monkeypatch):
    model, metadata, manifest = _release_payloads()
    base = "https://github.com/iFabbro/STMAA/releases/download/ppo-v1.2.3/"
    payloads = {
        base + "ppo-distribution-manifest.json": json.dumps(manifest).encode(),
        base + manifest["model"]["filename"]: model,
        base + manifest["runtime_manifest"]["filename"]: metadata,
    }
    monkeypatch.setattr(distribution, "_download", lambda url, limit: payloads[url])
    models = tmp_path / "models"
    models.mkdir()
    generation = models / manifest["model"]["filename"]
    generation.write_bytes(model)
    active = models / "ppo_trading_model.zip.metadata.json"
    previous = b'{"previous":"known-good"}'
    active.write_bytes(previous)

    real_sync = distribution._fsync_directory
    calls = 0

    def fail_once(directory):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("simulated directory fsync failure")
        real_sync(directory)

    monkeypatch.setattr(distribution, "_fsync_directory", fail_once)
    with pytest.raises(distribution.DistributionError, match="previous manifest restored"):
        distribution.install_release(base + "ppo-distribution-manifest.json", models)

    assert active.read_bytes() == previous
