from datetime import date, datetime, timezone
from hashlib import sha256

import pytest

from ppo_nextgen.market_data.provenance import (
    build_data_manifest,
    persist_data_manifest,
    persist_raw_snapshot,
)
from ppo_nextgen.market_data.provider import DailyBarsRequest, RawProviderPayload

UTC = timezone.utc


@pytest.fixture
def request_data():
    return DailyBarsRequest(
        symbols=("AAPL", "MSFT"),
        start_date=date(2026, 1, 1),
        end_date_exclusive=date(2026, 2, 1),
        feed="sip",
    )


@pytest.fixture
def response():
    return RawProviderPayload(
        provider="example",
        feed="sip",
        adapter_version="1.2.0",
        retrieved_at_utc=datetime(2026, 2, 2, 12, 0, tzinfo=UTC),
        payload=b'{"bars":[]}',
    )


def test_raw_snapshot_is_content_addressed_and_immutable(tmp_path, response):
    first = persist_raw_snapshot(tmp_path, response)
    second = persist_raw_snapshot(tmp_path, response)

    assert first == second
    assert (tmp_path / first["path"]).read_bytes() == response.payload
    assert first["sha256"] == sha256(response.payload).hexdigest()
    assert first["size_bytes"] == len(response.payload)


def test_raw_snapshot_rejects_conflicting_existing_content(tmp_path, response):
    snapshot = persist_raw_snapshot(tmp_path, response)
    target = tmp_path / snapshot["path"]
    target.write_bytes(b"corrupt")

    with pytest.raises(RuntimeError, match="corrupt"):
        persist_raw_snapshot(tmp_path, response)


def test_manifest_binds_request_adapter_and_raw_snapshot(
    tmp_path, request_data, response
):
    snapshot = persist_raw_snapshot(tmp_path, response)
    manifest = build_data_manifest(
        request_data,
        response,
        snapshot,
        contract_version="1.0.0-draft",
        source_revision="a" * 40,
    )

    persisted = persist_data_manifest(tmp_path, manifest)

    assert manifest["request"]["symbols"] == ["AAPL", "MSFT"]
    assert manifest["raw"] == snapshot
    assert persisted["manifest_sha256"] == manifest["manifest_sha256"]
    assert (tmp_path / persisted["manifest_path"]).is_file()


def test_manifest_rejects_feed_mismatch(request_data, response):
    mismatched = RawProviderPayload(
        provider=response.provider,
        feed="iex",
        adapter_version=response.adapter_version,
        retrieved_at_utc=response.retrieved_at_utc,
        payload=response.payload,
    )
    snapshot = {
        "path": f"raw/{mismatched.sha256}.bin",
        "sha256": mismatched.sha256,
        "size_bytes": mismatched.byte_length,
    }

    with pytest.raises(ValueError, match="feed do not match"):
        build_data_manifest(
            request_data,
            mismatched,
            snapshot,
            contract_version="1.0.0-draft",
            source_revision="a" * 40,
        )


def test_manifest_rejects_tampered_digest(tmp_path, request_data, response):
    snapshot = persist_raw_snapshot(tmp_path, response)
    manifest = build_data_manifest(
        request_data,
        response,
        snapshot,
        contract_version="1.0.0-draft",
        source_revision="a" * 40,
    )
    manifest["source_revision"] = "b" * 40

    with pytest.raises(ValueError, match="does not match"):
        persist_data_manifest(tmp_path, manifest)
