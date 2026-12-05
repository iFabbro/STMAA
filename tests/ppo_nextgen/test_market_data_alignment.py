from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from ppo_nextgen.market_data.models import BarRecord
from ppo_nextgen.market_data.alignment import (
    InstrumentCoverage,
    MissingSessionDataError,
    SessionStatusEvidence,
    align_multi_asset_bars,
)

UTC = timezone.utc
CLOSE_1 = datetime(2026, 1, 5, 21, 0, tzinfo=UTC)
CLOSE_2 = datetime(2026, 1, 6, 21, 0, tzinfo=UTC)


def make_bar(instrument_id, symbol, session_date, close):
    return BarRecord(
        instrument_id=instrument_id,
        provider_symbol=symbol,
        exchange="NASDAQ",
        currency="USD",
        asset_type="equity",
        session_date=session_date,
        provider_bar_timestamp_utc=close,
        session_open_at_utc=close - timedelta(hours=6, minutes=30),
        session_close_at_utc=close,
        available_at_utc=close + timedelta(minutes=15),
        retrieved_at_utc=close + timedelta(minutes=20),
        open=100.0,
        high=105.0,
        low=99.0,
        close=103.0,
        volume=1_000_000,
        provider="fixture",
        feed="sip",
        timeframe="1Day",
        adjustment="raw",
        source_row_sha256="a" * 64,
        availability_basis="policy_conservative",
        status="tradable",
    )


@pytest.fixture
def coverage():
    return (
        InstrumentCoverage("A", date(2026, 1, 5), "fixture", "c" * 64),
        InstrumentCoverage("B", date(2026, 1, 6), "fixture", "c" * 64),
        InstrumentCoverage(
            "C", date(2026, 1, 5), "fixture", "c" * 64, date(2026, 1, 5)
        ),
    )


def test_alignment_preserves_different_listing_and_delisting_dates(coverage):
    bars = [
        make_bar("A", "AAA", date(2026, 1, 5), CLOSE_1),
        make_bar("A", "AAA", date(2026, 1, 6), CLOSE_2),
        make_bar("B", "BBB", date(2026, 1, 6), CLOSE_2),
        make_bar("C", "CCC", date(2026, 1, 5), CLOSE_1),
    ]
    result = align_multi_asset_bars(
        bars, coverage, [date(2026, 1, 5), date(2026, 1, 6)]
    )

    statuses = {
        (cell.instrument_id, cell.session_date): cell.status
        for cell in result.cells
    }
    assert statuses[("B", date(2026, 1, 5))] == "pre_listing"
    assert statuses[("C", date(2026, 1, 6))] == "post_delisting"
    assert result.is_complete


def test_active_missing_session_fails_closed_and_is_not_forward_filled(coverage):
    bars = [
        make_bar("A", "AAA", date(2026, 1, 5), CLOSE_1),
        make_bar("B", "BBB", date(2026, 1, 6), CLOSE_2),
        make_bar("C", "CCC", date(2026, 1, 5), CLOSE_1),
    ]
    with pytest.raises(MissingSessionDataError) as error:
        align_multi_asset_bars(
            bars, coverage, [date(2026, 1, 5), date(2026, 1, 6)]
        )
    assert error.value.result.quality_failures == (
        ("A", date(2026, 1, 6)),
    )
    missing_cell = next(
        cell for cell in error.value.result.cells
        if cell.instrument_id == "A" and cell.session_date == date(2026, 1, 6)
    )
    assert missing_cell.status == "provider_missing"
    assert missing_cell.bar is None


def test_sourced_halt_is_explicit_not_provider_omission(coverage):
    bars = [
        make_bar("A", "AAA", date(2026, 1, 5), CLOSE_1),
        make_bar("B", "BBB", date(2026, 1, 6), CLOSE_2),
        make_bar("C", "CCC", date(2026, 1, 5), CLOSE_1),
    ]
    evidence = SessionStatusEvidence(
        status="halted_no_trade",
        source="exchange_fixture",
        source_sha256="b" * 64,
    )
    result = align_multi_asset_bars(
        bars, coverage, [date(2026, 1, 5), date(2026, 1, 6)],
        status_evidence={("A", date(2026, 1, 6)): evidence},
    )
    cell = next(
        cell for cell in result.cells
        if cell.instrument_id == "A" and cell.session_date == date(2026, 1, 6)
    )
    assert cell.status == "halted_no_trade"
    assert cell.evidence == evidence
    assert result.is_complete


def test_corrupt_bar_fails_before_alignment(coverage):
    corrupt = replace(
        make_bar("A", "AAA", date(2026, 1, 5), CLOSE_1),
        close=float("nan"),
    )
    with pytest.raises(ValueError, match="finite number"):
        align_multi_asset_bars(
            [corrupt], coverage, [date(2026, 1, 5), date(2026, 1, 6)],
            fail_on_missing=False,
        )


def test_non_session_date_rejected(coverage):
    with pytest.raises(ValueError, match="not an NYSE session"):
        align_multi_asset_bars(
            [], coverage, [date(2026, 1, 1)], fail_on_missing=False
        )


def test_incomplete_expected_session_sequence_is_rejected(coverage):
    with pytest.raises(ValueError, match="omit an expected NYSE session"):
        align_multi_asset_bars(
            [], coverage, [date(2026, 1, 5), date(2026, 1, 7)],
            fail_on_missing=False,
        )


def test_bar_outside_instrument_active_dates_is_rejected(coverage):
    post_delisting_bar = make_bar(
        "C", "CCC", date(2026, 1, 6), CLOSE_2
    )
    with pytest.raises(ValueError, match="conflicts with instrument active dates"):
        align_multi_asset_bars(
            [post_delisting_bar], coverage,
            [date(2026, 1, 5), date(2026, 1, 6)],
            fail_on_missing=False,
        )



def test_instrument_coverage_requires_source_provenance():
    with pytest.raises(ValueError, match="coverage source"):
        InstrumentCoverage("A", date(2026, 1, 5), "", "c" * 64)
    with pytest.raises(ValueError, match="coverage source_sha256"):
        InstrumentCoverage("A", date(2026, 1, 5), "fixture", "invalid")
