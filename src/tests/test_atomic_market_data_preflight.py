"""Atomic preflight regression for stale quotes in multi-symbol rebalances."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from src.execution.broker_executor import BrokerExecutor
from src.strategy.weight_interface import PortfolioWeights


@pytest.fixture
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALPACA_API_KEY", "test-key")
    monkeypatch.setenv("ALPACA_API_SECRET", "test-secret")
    monkeypatch.setenv(
        "STMAA_BROKER_STATE_FILE",
        str(tmp_path / "state" / "broker_state.json"),
    )


def test_stale_quote_for_one_symbol_blocks_entire_multi_symbol_rebalance(
    isolated_env, monkeypatch
):
    """A valid quote for one symbol must not permit a partial rebalance."""
    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {
            "AAPL": {
                "price": 100.0,
                "timestamp": (now - timedelta(seconds=10)).isoformat(),
                "spread_pct": 0.2,
            },
            "MSFT": {
                "price": 200.0,
                "timestamp": (now - timedelta(minutes=10)).isoformat(),
                "spread_pct": 0.2,
            },
        },
    )
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(
        RuntimeError,
        match="valid prices unavailable for: MSFT",
    ):
        executor.execute_weights(
            PortfolioWeights(
                weights=np.array([0.1, 0.1]),
                tickers=["AAPL", "MSFT"],
            )
        )

    assert submitted == []
