from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

import pytest

from ppo_nextgen.market_data.provider import (
    CorporateActionsRequest,
    DailyBarsRequest,
    RawProviderPayload,
)

UTC = timezone.utc


def test_daily_bars_request_accepts_raw_daily_window():
    request = DailyBarsRequest(
        symbols=("AAPL", "MSFT"),
        start_date=date(2026, 1, 1),
        end_date_exclusive=date(2026, 2, 1),
        feed="sip",
    )

    assert request.timeframe == "1Day"
    assert request.adjustment == "raw"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"symbols": ()}, "non-empty tuple"),
        ({"symbols": ("AAPL", "aapl")}, "unique"),
        ({"symbols": ("AAPL", "")}, "non-empty strings"),
        ({"timeframe": "5Min"}, "only 1Day"),
        ({"adjustment": "all"}, "only raw"),
        ({"feed": ""}, "feed"),
        ({"end_date_exclusive": date(2025, 12, 31)}, "after start_date"),
        ({"start_date": datetime(2026, 1, 1, tzinfo=UTC)}, "must be a date"),
    ],
)
def test_daily_bars_request_rejects_invalid_parameters(changes, message):
    values = {
        "symbols": ("AAPL",),
        "start_date": date(2026, 1, 1),
        "end_date_exclusive": date(2026, 2, 1),
        "feed": "sip",
    }
    values.update(changes)

    with pytest.raises(ValueError, match=message):
        DailyBarsRequest(**values)


def test_corporate_actions_request_validates_symbol_and_date_window():
    request = CorporateActionsRequest(
        symbols=("AAPL",),
        start_date=date(2026, 1, 1),
        end_date_exclusive=date(2026, 2, 1),
        feed="sip",
    )

    assert request.symbols == ("AAPL",)


def test_raw_provider_payload_exposes_byte_integrity_metadata():
    payload = b'{"bars":[]}'
    response = RawProviderPayload(
        provider="example",
        feed="sip",
        adapter_version="1.0.0",
        retrieved_at_utc=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        payload=payload,
    )

    assert response.sha256 == sha256(payload).hexdigest()
    assert response.byte_length == len(payload)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("provider", "", "provider"),
        ("feed", "", "feed"),
        ("adapter_version", "", "adapter_version"),
        ("retrieved_at_utc", datetime(2026, 1, 2, 12, 0), "UTC"),
        (
            "retrieved_at_utc",
            datetime(2026, 1, 2, 12, 0, tzinfo=timezone(timedelta(hours=1))),
            "UTC",
        ),
        ("payload", b"", "non-empty bytes"),
        ("payload", "not bytes", "non-empty bytes"),
    ],
)
def test_raw_provider_payload_rejects_invalid_metadata(field, value, message):
    values = {
        "provider": "example",
        "feed": "sip",
        "adapter_version": "1.0.0",
        "retrieved_at_utc": datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        "payload": b"{}",
    }
    values[field] = value

    with pytest.raises(ValueError, match=message):
        RawProviderPayload(**values)
