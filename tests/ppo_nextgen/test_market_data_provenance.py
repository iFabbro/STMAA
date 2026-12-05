from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

import pytest

from ppo_nextgen.market_data.alignment import InstrumentCoverage
from ppo_nextgen.market_data.models import BarRecord, CorporateAction
from ppo_nextgen.market_data.provenance import (
    build_data_manifest,
    persist_canonical_artifact,
    persist_data_manifest,
    persist_raw_snapshot,
)
from ppo_nextgen.market_data.provider import (
    CorporateActionsRequest,
    DailyBarsRequest,
    RawProviderPayload,
)

UTC = timezone.utc
CLOSE = datetime(2026, 1, 5, 21, 0, tzinfo=UTC)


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


@pytest.fixture
def canonical_bar():
    return BarRecord(
        instrument_id="US0378331005",
        provider_symbol="AAPL",
        exchange="NASDAQ",
        currency="USD",
        asset_type="equity",
        session_date=date(2026, 1, 5),
        provider_bar_timestamp_utc=CLOSE,
        session_open_at_utc=CLOSE - timedelta(hours=6, minutes=30),
        session_close_at_utc=CLOSE,
        available_at_utc=CLOSE + timedelta(minutes=15),
        retrieved_at_utc=CLOSE + timedelta(minutes=20),
        open=250.0,
        high=255.0,
        low=248.0,
        close=253.0,
        volume=1_000_000,
        provider="example",
        feed="sip",
        timeframe="1Day",
        adjustment="raw",
        source_row_sha256="a" * 64,
        availability_basis="policy_conservative",
        status="tradable",
    )


def test_raw_snapshot_is_content_addressed_and_immutable(tmp_path, response):
    first = persist_raw_snapshot(tmp_path, response)
    second = persist_raw_snapshot(tmp_path, response)

    assert first == second
    assert (tmp_path / first["path"]).read_bytes() == response.payload
    assert first["sha256"] == sha256(response.payload).hexdigest()
    assert first["size_bytes"] == len(response.payload)
    assert first["row_count"] == "UNKNOWN"


def test_raw_snapshot_rejects_conflicting_existing_content(tmp_path, response):
    snapshot = persist_raw_snapshot(tmp_path, response)
    target = tmp_path / snapshot["path"]
    target.write_bytes(b"corrupt")

    with pytest.raises(RuntimeError, match="corrupt"):
        persist_raw_snapshot(tmp_path, response)


def test_canonical_artifact_is_content_addressed_and_deterministic(
    tmp_path, canonical_bar
):
    first = persist_canonical_artifact(tmp_path, "daily_bars", [canonical_bar])
    second = persist_canonical_artifact(tmp_path, "daily_bars", [canonical_bar])

    assert first == second
    assert first["row_count"] == 1
    assert first["sha256"] == sha256(
        (tmp_path / first["path"]).read_bytes()
    ).hexdigest()
    assert first["size_bytes"] == len((tmp_path / first["path"]).read_bytes())


def test_manifest_binds_canonical_artifact_and_calendar(
    tmp_path, request_data, response, canonical_bar
):
    snapshot = persist_raw_snapshot(tmp_path, response)
    canonical = persist_canonical_artifact(
        tmp_path, "daily_bars", [canonical_bar]
    )
    manifest = build_data_manifest(
        request_data,
        response,
        snapshot,
        contract_version="1.0.0-draft",
        source_revision="a" * 40,
        canonical_artifact=canonical,
        instrument_coverage=(
            InstrumentCoverage(
                "US0378331005", date(2026, 1, 1), "fixture", "c" * 64
            ),
        ),
    )
    persisted = persist_data_manifest(tmp_path, manifest)

    assert manifest["request"]["symbols"] == ["AAPL", "MSFT"]
    assert manifest["raw_snapshot"] == snapshot
    assert manifest["canonical_artifact"] == canonical
    assert manifest["calendar"]["calendar_id"] == "NYSE"
    assert manifest["calendar"]["exchange_timezone"] == "America/New_York"
    assert "calendar_provider_version" in manifest["calendar"]
    assert "calendar_timezone_database_version" in manifest["calendar"]
    assert "zoneinfo_timezone_database_version" in manifest["calendar"]
    assert manifest["corporate_actions"]["status"] == "UNKNOWN"
    assert manifest["instrument_universe"]["point_in_time_membership"] == "CAPTURED"
    assert manifest["instrument_universe"]["coverage"][0]["source_sha256"] == "c" * 64
    assert persisted["manifest_sha256"] == manifest["manifest_sha256"]
    assert (tmp_path / persisted["manifest_path"]).is_file()


def test_manifest_binds_corporate_action_raw_and_canonical_lineage(
    tmp_path, request_data, response, canonical_bar
):
    snapshot = persist_raw_snapshot(tmp_path, response)
    canonical = persist_canonical_artifact(
        tmp_path, "daily_bars", [canonical_bar]
    )
    action_request = CorporateActionsRequest(
        symbols=("AAPL",),
        start_date=date(2026, 1, 1),
        end_date_exclusive=date(2026, 2, 1),
        feed="sip",
    )
    action_response = RawProviderPayload(
        provider="example",
        feed="sip",
        adapter_version="1.2.0",
        retrieved_at_utc=datetime(2026, 2, 2, 12, 5, tzinfo=UTC),
        payload=b'{"actions":[]}',
    )
    action_snapshot = persist_raw_snapshot(tmp_path, action_response)
    action = CorporateAction(
        instrument_id="US0378331005",
        event_type="split",
        effective_at_utc=datetime(2026, 1, 6, 14, 30, tzinfo=UTC),
        available_at_utc=datetime(2026, 1, 5, 21, 5, tzinfo=UTC),
        availability_basis="policy_conservative",
        announcement_at_utc=CLOSE,
        ex_date=date(2026, 1, 6),
        source="example",
        source_sha256="b" * 64,
        ratio=4.0,
    )
    action_canonical = persist_canonical_artifact(
        tmp_path, "corporate_actions", [action]
    )
    manifest = build_data_manifest(
        request_data,
        response,
        snapshot,
        contract_version="1.0.0-draft",
        source_revision="a" * 40,
        canonical_artifact=canonical,
        corporate_actions=(
            action_request, action_response, action_snapshot, action_canonical
        ),
    )

    lineage = manifest["corporate_actions"]
    assert lineage["status"] == "CAPTURED"
    assert lineage["request"]["symbols"] == ["AAPL"]
    assert lineage["raw_snapshot"] == action_snapshot
    assert lineage["canonical_artifact"] == action_canonical


def test_manifest_rejects_feed_mismatch(request_data, response, canonical_bar):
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
        "row_count": "UNKNOWN",
    }
    canonical = {
        "path": "canonical/daily_bars-" + "c" * 64 + ".jsonl",
        "sha256": "c" * 64,
        "size_bytes": 1,
        "row_count": 1,
    }

    with pytest.raises(ValueError, match="feed do not match"):
        build_data_manifest(
            request_data,
            mismatched,
            snapshot,
            contract_version="1.0.0-draft",
            source_revision="a" * 40,
            canonical_artifact=canonical,
        )


def test_manifest_rejects_tampered_digest(
    tmp_path, request_data, response, canonical_bar
):
    snapshot = persist_raw_snapshot(tmp_path, response)
    canonical = persist_canonical_artifact(
        tmp_path, "daily_bars", [canonical_bar]
    )
    manifest = build_data_manifest(
        request_data,
        response,
        snapshot,
        contract_version="1.0.0-draft",
        source_revision="a" * 40,
        canonical_artifact=canonical,
    )
    manifest["source_revision"] = "b" * 40

    with pytest.raises(ValueError, match="does not match"):
        persist_data_manifest(tmp_path, manifest)


def test_empty_corporate_action_history_is_a_valid_canonical_artifact(tmp_path):
    artifact = persist_canonical_artifact(tmp_path, "corporate_actions", [])
    assert artifact["row_count"] == 0
    assert artifact["size_bytes"] == 0
    assert (tmp_path / artifact["path"]).read_bytes() == b""
