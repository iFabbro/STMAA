from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import numpy as np
import pytest
from alpaca.common.exceptions import APIError

from src.execution.broker_executor import BrokerExecutor, RiskEngine, _validate_risk_limits
from src.strategy.weight_interface import PortfolioWeights


@pytest.fixture
def alpaca_env(monkeypatch, tmp_path):
    # Keep each test's broker state isolated; never inherit pending orders from
    # a developer workspace or a previous test run.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALPACA_API_KEY", "test-key")
    monkeypatch.setenv("ALPACA_API_SECRET", "test-secret")
    monkeypatch.setenv(
        "STMAA_CONFIGURED_SYMBOLS",
        "AAPL,GOOGL,MSFT,SPY,QQQ,TSLA,NVDA,AMZN,META,NFLX,IBM,BTCUSD,XYZ,BRK.B,A,B,C,T0,T1,T2,T3,T4,T5,T6,T7,T8,T9,T10",
    )
    # Broker-executor unit tests use a deterministic empty activity history.
    # Dedicated corporate-action tests exercise the real reconciler.
    monkeypatch.setattr(
        BrokerExecutor,
        "reconcile_corporate_actions",
        lambda self, configured_symbols, positions=None: {
            "new_activity_count": 0,
            "blocked_symbols": [],
        },
    )


def test_executor_creation_structure(alpaca_env):
    executor = BrokerExecutor(paper_trading=True)

    assert executor.paper_trading is True
    assert executor.state_file.exists()


def test_execute_weights_mock(alpaca_env, monkeypatch):
    executor = BrokerExecutor()

    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 500000.0,
            "portfolio_value": 500000.0,
            "buying_power": 500000.0,
            "equity": 500000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: {
            "AAPL": 100.0,
            "GOOGL": 200.0,
            "MSFT": 300.0,
        },
    )
    # A rebalance cycle must submit only one order, then refresh broker state
    # on the next cycle before considering another symbol.
    submitted_symbols = []

    def submit_order(request):
        submitted_symbols.append(request.symbol)
        return type(
            "_OrderResponse",
            (),
            {
                "id": f"order-{request.symbol}", "status": "accepted",
                "type": request.type, "limit_price": getattr(request, "limit_price", None),
            },
        )()

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)

    weights = PortfolioWeights(
        weights=np.array([0.4, 0.3, 0.3]),
        tickers=["AAPL", "GOOGL", "MSFT"],
    )

    result = executor.execute_weights(weights)

    assert "orders" in result
    assert len(result["orders"]) == 1
    assert submitted_symbols == [result["orders"][0]["ticker"]]
    assert result["timestamp"] is not None
    for order in result["orders"]:
        order_timestamp = datetime.fromisoformat(order["timestamp"])
        assert order_timestamp.tzinfo is not None
        assert order_timestamp.utcoffset() == timedelta(0)


@pytest.mark.parametrize("changed_snapshot", ["account", "positions", "open_orders"])
def test_execute_weights_revalidates_broker_snapshot_before_first_submission(
    alpaca_env, monkeypatch, changed_snapshot
):
    executor = BrokerExecutor(configured_symbols=["AAPL"])
    account = {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_identity_verified": True,
        "account_id": "paper-account",
    }
    account_reads = {"count": 0}

    def get_account():
        account_reads["count"] += 1
        result = dict(account)
        if changed_snapshot == "account" and account_reads["count"] > 1:
            result["buying_power"] -= 100.0
        return result

    position_reads = {"count": 0}

    def get_positions():
        position_reads["count"] += 1
        if changed_snapshot == "positions" and position_reads["count"] > 1:
            return {"AAPL": {"qty": 1.0, "market_value": 100.0}}
        return {}

    order_reads = {"count": 0}

    def get_open_orders():
        order_reads["count"] += 1
        if changed_snapshot == "open_orders" and order_reads["count"] > 1:
            return [type("SnapshotOrder", (), {"id": "open-1", "symbol": "AAPL", "side": "buy", "status": "accepted", "qty": 1, "filled_qty": 0})()]
        return []

    monkeypatch.setattr(executor, "get_account_status", get_account)
    monkeypatch.setattr(executor, "get_positions", get_positions)
    monkeypatch.setattr(executor, "_get_open_orders", get_open_orders)
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: {"AAPL": 100.0},
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: pytest.fail("Broker order must not be submitted after snapshot drift"),
    )

    with pytest.raises(RuntimeError, match="changed after sizing"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["AAPL"])
        )

    assert account_reads["count"] == 2
    assert position_reads["count"] == (1 if changed_snapshot == "account" else 2)
    assert order_reads["count"] == (2 if changed_snapshot == "open_orders" else 1)


class _FakeOrder:
    def __init__(self, status, qty=0, filled_qty=0, limit_price=None, notional=None, symbol="AAPL"):
        self.id = f"fake-{symbol}-{status}"
        self.status = status
        self.side = "buy"
        self.qty = qty
        self.filled_qty = filled_qty
        self.limit_price = limit_price
        self.notional = notional
        self.symbol = symbol


def test_execute_weights_reconciles_corporate_actions_before_market_data(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(configured_symbols=["AAPL", "MSFT"])
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 10000.0,
            "portfolio_value": 10000.0,
            "buying_power": 10000.0,
            "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    positions = {"AAPL": {"qty": 2.0, "market_value": 200.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    observed = {}

    def reject_reconciliation(symbols, positions=None):
        observed["symbols"] = tuple(symbols)
        observed["positions"] = positions
        raise RuntimeError("corporate-action reconciliation unavailable")

    monkeypatch.setattr(executor, "reconcile_corporate_actions", reject_reconciliation)
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: pytest.fail("Market data must not be read after reconciliation failure"),
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: pytest.fail("No broker order may be submitted"),
    )

    with pytest.raises(RuntimeError, match="corporate-action reconciliation unavailable"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["AAPL"])
        )

    assert observed["symbols"] == ("AAPL", "MSFT")
    assert observed["positions"] is positions


def test_execute_weights_fails_closed_without_configured_corporate_action_universe(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(configured_symbols=[])
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 10000.0,
            "portfolio_value": 10000.0,
            "buying_power": 10000.0,
            "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: pytest.fail("Market data must not be read without a configured universe"),
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: pytest.fail("No broker order may be submitted"),
    )

    with pytest.raises(RuntimeError, match="Configured corporate-action universe is unavailable"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["AAPL"])
        )


def test_execute_weights_rejects_target_outside_configured_universe(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(configured_symbols=["AAPL"])
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 10000.0,
            "portfolio_value": 10000.0,
            "buying_power": 10000.0,
            "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: pytest.fail("Unconfigured targets must be rejected before market data"),
    )

    with pytest.raises(RuntimeError, match="outside the configured PPO universe.*MSFT"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["MSFT"])
        )


def test_execute_weights_rejects_unconfigured_existing_holding(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(configured_symbols=["AAPL", "MSFT"])
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 10000.0,
            "portfolio_value": 10000.0,
            "buying_power": 10000.0,
            "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(
        executor,
        "get_positions",
        lambda: {"SPIN": {"qty": 5.0, "market_value": 500.0}},
    )
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: pytest.fail("External holdings must be rejected before market data"),
    )

    with pytest.raises(RuntimeError, match="outside the configured PPO universe.*SPIN"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["AAPL"])
        )


def test_reserved_notional_counts_accepted(alpaca_env):
    executor = BrokerExecutor()
    orders = [_FakeOrder("accepted", qty=10, filled_qty=0, limit_price=100.0, symbol="AAPL")]
    reserved = executor._get_reserved_notional(orders, prices={"AAPL": 100.0})
    assert reserved == 1000.0


def test_reserved_notional_counts_full_partially_filled_order_until_reconciled(alpaca_env):
    executor = BrokerExecutor()
    orders = [_FakeOrder("partially_filled", qty=10, filled_qty=4, limit_price=50.0, symbol="MSFT")]
    reserved = executor._get_reserved_notional(orders, prices={"MSFT": 50.0})
    # Broker position snapshots may lag fills; reserve the original notional.
    assert reserved == 500.0


def test_reserved_notional_ignores_filled(alpaca_env):
    executor = BrokerExecutor()
    orders = [_FakeOrder("filled", qty=10, filled_qty=10, limit_price=50.0, symbol="GOOGL")]
    reserved = executor._get_reserved_notional(orders, prices={"GOOGL": 50.0})
    assert reserved == 0.0


def test_execute_weights_uses_residual_budget(alpaca_env, monkeypatch):
    executor = BrokerExecutor()

    executor.state["risk_peak_portfolio_value"] = 1000.0
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 500000.0,
            "portfolio_value": 1000.0,
            "buying_power": 1000.0,
            "equity": 1000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(
        executor,
        "_get_open_orders",
        lambda: [_FakeOrder("accepted", qty=2, filled_qty=0, limit_price=100.0, symbol="MSFT")],
    )
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: {"AAPL": 100.0, "GOOGL": 100.0},
    )

    # The first broker submission raises (the test environment has no valid
    # broker credentials). Its outcome is ambiguous, so later symbols must not
    # be submitted in the same rebalance and the intent must remain persisted.
    weights = PortfolioWeights(weights=np.array([0.5, 0.5]), tickers=["AAPL", "GOOGL"])
    result = executor.execute_weights(weights)

    assert len(result["orders"]) == 1
    assert result["orders"][0]["ticker"] == "AAPL"
    assert result["orders"][0]["status"] == "unresolved"
    assert "AAPL" in executor.state["order_submission_unresolved"]
    assert "GOOGL" not in executor.state["order_submission_unresolved"]


def test_risk_gate_blocks_on_drawdown(alpaca_env):
    executor = BrokerExecutor()
    # Explicitly mark the high-water mark as verified. Legacy peak_equity
    # alone is intentionally ignored by _get_peak_equity.
    executor.state.update({
        "account_id": "account-A",
        "account_mode": "paper",
        "peak_equity": 1000.0,
        "risk_peak_portfolio_value": 1000.0,
        "peak_equity_source": "verified_account",
        "risk_peak_equity_source": "alpaca_account",
        "risk_peak_account_mode": "paper",
        "risk_peak_account_id": "account-A",
        "peak_equity_account_mode": "paper",
        "peak_equity_account_id": "account-A",
    })
    executor._current_account_identity_verified = True
    capped, block = executor._risk_gate(800.0, 500.0)
    assert capped == 0.0
    assert block and block.startswith("max_drawdown")


def test_risk_gate_caps_exposure(alpaca_env):
    executor = BrokerExecutor()
    executor.state["peak_equity"] = 1000.0
    capped, block = executor._risk_gate(970.0, 800.0)
    assert capped <= 500.0
    assert block is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_portfolio_exposure", -0.1),
        ("max_portfolio_exposure", 1.01),
        ("max_portfolio_exposure", float("nan")),
        ("max_drawdown", 0.0),
        ("max_drawdown", 1.0),
        ("max_drawdown", float("inf")),
    ],
)
def test_account_risk_limits_reject_invalid_values(key, value):
    limits = {
        "max_portfolio_exposure": 0.50,
        "max_position_pct": 0.20,
        "max_drawdown": 0.15,
    }
    limits[key] = value
    with pytest.raises(ValueError):
        _validate_risk_limits(limits)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_position_pct": -0.1},
        {"max_position_pct": 1.01},
        {"max_exposure_pct": -0.1},
        {"max_exposure_pct": float("nan")},
        {"max_symbol_concentration_pct": -0.1},
        {"max_symbol_concentration_pct": float("inf")},
    ],
)
def test_risk_engine_rejects_invalid_limits(kwargs):
    with pytest.raises(ValueError, match="must be|finite"):
        RiskEngine(**kwargs)


def test_risk_engine_limits_position(alpaca_env):
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50)
    allowed, block = engine.allow("AAPL", 2000.0, 10000.0, {"AAPL": {"market_value": 0.0}}, reserved_notional=0.0)
    assert allowed == 1000.0
    assert block is None


def test_risk_engine_blocks_when_no_budget(alpaca_env):
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50)
    allowed, block = engine.allow("AAPL", 1000.0, 10000.0, {"AAPL": {"market_value": 0.0}}, reserved_notional=6000.0)
    assert allowed == 0.0
    assert block == "risk_block"


def test_risk_engine_limits_symbol_concentration(alpaca_env):
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50, max_symbol_concentration_pct=0.05)
    allowed, block = engine.allow("AAPL", 2000.0, 10000.0, {"AAPL": {"market_value": 0.0}}, reserved_notional=0.0)
    assert allowed == 500.0
    assert block is None


def test_risk_engine_blocks_when_total_exposure_breached(alpaca_env):
    """Ordini riservati (4500) + posizioni aperte (3000) superano il 50% (5000): blocco."""
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50, max_symbol_concentration_pct=0.05)
    allowed, block = engine.allow("AAPL", 1000.0, 10000.0, {"AAPL": {"market_value": 0.0}, "MSFT": {"market_value": 3000.0}}, reserved_notional=4500.0)
    assert allowed == 0.0
    assert block == "risk_block"


def test_risk_engine_open_positions_reduce_exposure_budget(alpaca_env):
    """Le posizioni gia' aperte (4500) lasciano solo 500 di budget sul 50% di 10000."""
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50)
    positions = {"AAPL": {"market_value": 0.0}, "MSFT": {"market_value": 4500.0}}
    allowed, block = engine.allow("AAPL", 1000.0, 10000.0, positions, reserved_notional=0.0)
    assert allowed == 500.0
    assert block is None


def test_risk_engine_low_open_positions_do_not_limit(alpaca_env):
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.10, max_exposure_pct=0.50)
    positions = {"AAPL": {"market_value": 0.0}, "MSFT": {"market_value": 3000.0}}
    allowed, block = engine.allow("AAPL", 1000.0, 10000.0, positions, reserved_notional=0.0)
    assert allowed == 1000.0
    assert block is None


def test_risk_engine_existing_position_is_returned_to_budget(alpaca_env):
    """target_notional sostituisce la posizione esistente: il suo valore torna al budget."""
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.20, max_exposure_pct=0.50)
    positions = {"AAPL": {"market_value": 1000.0}, "MSFT": {"market_value": 3500.0}}
    allowed, block = engine.allow("AAPL", 2000.0, 10000.0, positions, reserved_notional=0.0)
    assert allowed == 1500.0  # 5000 - 4500 + 1000
    assert block is None


def test_risk_engine_short_position_uses_absolute_value(alpaca_env):
    from src.execution.broker_executor import RiskEngine
    engine = RiskEngine(max_position_pct=0.20, max_exposure_pct=0.50)
    positions = {"AAPL": {"market_value": -1000.0}, "MSFT": {"market_value": 3500.0}}
    allowed, block = engine.allow("AAPL", 2000.0, 10000.0, positions, reserved_notional=0.0)
    assert allowed == 1500.0
    assert block is None


def test_portfolio_manager_scales_weights(alpaca_env):
    from src.execution.broker_executor import PortfolioManager
    from src.strategy.weight_interface import PortfolioWeights
    import numpy as np
    pm = PortfolioManager(max_total_exposure_pct=0.50, max_symbol_count=10)
    weights = PortfolioWeights(weights=np.array([0.6, 0.4]), tickers=["AAPL", "MSFT"])
    scaled, block = pm.allocate(weights, 10000.0, {"AAPL": {"market_value": 1000.0}}, reserved_notional=4000.0)
    assert block is None
    assert round(float(scaled.weights.sum()), 6) <= 1.0


def test_portfolio_manager_blocks_too_many_symbols(alpaca_env):
    from src.execution.broker_executor import PortfolioManager
    from src.strategy.weight_interface import PortfolioWeights
    import numpy as np
    pm = PortfolioManager(max_total_exposure_pct=0.50, max_symbol_count=1)
    weights = PortfolioWeights(weights=np.array([1.0, 0.0]), tickers=["AAPL", "MSFT"])
    scaled, block = pm.allocate(weights, 10000.0, {}, reserved_notional=0.0)
    assert block == "max_symbol_count"


def test_risk_gate_initializes_from_verified_account_equity_not_configured_capital(alpaca_env):
    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state.pop("peak_equity", None)
    executor.state.pop("risk_peak_portfolio_value", None)

    capped, block = executor._risk_gate(100000.0, 50000.0)

    assert block is None
    assert capped == pytest.approx(50000.0)
    assert executor.state["risk_peak_portfolio_value"] == pytest.approx(100000.0)


def test_risk_gate_ignores_unverified_legacy_peak_and_reanchors_to_current_equity(alpaca_env):
    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state["peak_equity"] = 500000.0  # legacy value without provenance
    executor.state["risk_peak_portfolio_value"] = 100000.0

    capped, block = executor._risk_gate(90000.0, 40000.0)

    assert block is None
    assert capped == pytest.approx(40000.0)
    assert executor.state["risk_peak_portfolio_value"] == pytest.approx(90000.0)
    assert executor.state["peak_equity_source"] == "verified_account"
    assert executor.state["risk_peak_equity_source"] == "alpaca_account"


def test_explicit_liquidation_cancels_open_orders_and_closes_long_and_short_positions(alpaca_env):
    from types import SimpleNamespace

    class FakeTradingClient:
        def __init__(self):
            self.cancelled = []
            self.closed = []

        def cancel_order_by_id(self, order_id):
            self.cancelled.append(order_id)

        def get_all_positions(self):
            return [
                SimpleNamespace(symbol="AAPL", qty="3"),
                SimpleNamespace(symbol="TSLA", qty="-2"),
                SimpleNamespace(symbol="ZERO", qty="0"),
            ]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id=f"close-{symbol}", status="accepted")

    executor = BrokerExecutor()
    fake = FakeTradingClient()
    executor.trading_client = fake
    executor._get_open_orders = lambda: []

    orders = executor._liquidate_all_positions(
        [SimpleNamespace(id="open-1"), SimpleNamespace(id="open-2")]
    )

    assert fake.cancelled == ["open-1", "open-2"]
    assert fake.closed == ["AAPL", "TSLA"]
    assert [order["ticker"] for order in orders] == ["AAPL", "TSLA"]
    assert [order["quantity"] for order in orders] == [3.0, 2.0]


def test_explicit_liquidation_aborts_if_open_order_cannot_be_cancelled(alpaca_env):
    from types import SimpleNamespace

    class FakeTradingClient:
        def cancel_order_by_id(self, order_id):
            raise RuntimeError("cancel failed")

        def get_all_positions(self):
            raise AssertionError("Must not query/close positions after failed cancellation")

    executor = BrokerExecutor()
    executor.trading_client = FakeTradingClient()

    with pytest.raises(RuntimeError, match="cancel failed"):
        executor._liquidate_all_positions([SimpleNamespace(id="open-1")])

def test_explicit_liquidation_waits_for_open_orders_to_clear(alpaca_env):
    from types import SimpleNamespace

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def cancel_order_by_id(self, order_id):
            return None

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="3")]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="close", status="accepted")

    executor = BrokerExecutor()
    fake = FakeTradingClient()
    executor.trading_client = fake
    executor._get_open_orders = lambda: [SimpleNamespace(id="still-open")]

    with pytest.raises(RuntimeError, match="broker confirms unrelated open orders are cancelled"):
        executor._liquidate_all_positions([SimpleNamespace(id="open-1")])
    assert fake.closed == []





def test_get_positions_fails_closed_when_broker_api_is_unavailable(alpaca_env):
    class FailingTradingClient:
        def get_all_positions(self):
            raise ConnectionError("broker API unavailable")

    executor = BrokerExecutor()
    executor.trading_client = FailingTradingClient()

    with pytest.raises(RuntimeError, match="Unable to retrieve broker positions"):
        executor.get_positions()


def test_execute_weights_does_not_submit_orders_when_positions_are_unreadable(
    alpaca_env, monkeypatch
):
    class FakeTradingClient:
        def __init__(self):
            self.submitted = []

        def submit_order(self, request):
            self.submitted.append(request)
            raise AssertionError("No order may be submitted when positions are unreadable")

    executor = BrokerExecutor()
    fake_client = FakeTradingClient()
    executor.trading_client = fake_client
    monkeypatch.setattr(
        executor,
        "get_account_status",
        lambda: {
            "cash": 10000.0,
            "portfolio_value": 10000.0,
            "buying_power": 10000.0,
            "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor,
        "get_positions",
        lambda: (_ for _ in ()).throw(
            RuntimeError("Unable to retrieve broker positions; refusing to execute trades")
        ),
    )

    weights = PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])

    with pytest.raises(RuntimeError, match="Unable to retrieve broker positions"):
        executor.execute_weights(weights)

    assert fake_client.submitted == []



def test_execute_weights_holds_position_when_target_is_unchanged(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 9000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": 1000.0, "qty": 10.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request) or SimpleNamespace(id="unexpected", status="accepted"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert result["orders"] == []
    assert submitted == []


def test_execute_weights_sells_only_delta_when_target_is_reduced(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 9000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": 1000.0, "qty": 10.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="delta-sell", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.05]), tickers=["AAPL"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].qty == pytest.approx(5.0)
    assert str(submitted[0].side).lower().endswith("sell")


def test_execute_weights_zero_target_closes_position(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 9000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": 200.0, "qty": 2.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="close-position", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["AAPL"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].qty == pytest.approx(2.0)
    assert str(submitted[0].side).lower().endswith("sell")


def test_execute_weights_skips_symbol_with_existing_open_order(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 9000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(
        executor, "_get_open_orders",
        lambda: [SimpleNamespace(symbol="AAPL", qty="10", filled_qty="0",
                                 limit_price=None, notional=None, status="accepted")],
    )
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request) or SimpleNamespace(id="unexpected", status="accepted"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert result["orders"] == []
    assert submitted == []


def test_drawdown_risk_gate_does_not_implicitly_liquidate_positions(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state.update({
        "account_id": "account-A",
        "account_mode": "paper",
        "risk_peak_portfolio_value": 10000.0,
        "risk_peak_equity_source": "alpaca_account",
        "risk_peak_account_mode": "paper",
        "risk_peak_account_id": "account-A",
    })
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 7500.0, "portfolio_value": 8000.0,
        "buying_power": 8000.0, "equity": 8000.0,
        "account_data_fresh": True, "account_id": "account-A",
    })
    # The mocked account snapshot represents a successful response with a
    # verified current account ID; the real get_account_status sets this flag.
    executor._current_account_identity_verified = True
    positions = {"AAPL": {"market_value": 500.0, "qty": 5.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request) or SimpleNamespace(id="unexpected", status="accepted"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["AAPL"])
    )

    assert result["orders"] == []
    assert submitted == []


def test_portfolio_manager_symbol_limit_blocks_execution(alpaca_env, monkeypatch):
    tickers = [f"T{i}" for i in range(11)]
    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor, "_get_prices_from_bars",
        lambda requested: {ticker: 100.0 for ticker in requested},
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: pytest.fail("No order should be submitted when symbol limit blocks execution"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.full(len(tickers), 1.0 / len(tickers)), tickers=tickers)
    )

    assert result["orders"] == []


def test_multi_symbol_rebalance_submits_one_order_per_cycle_within_gross_exposure_cap(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    tickers = [f"T{i}" for i in range(10)]
    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor, "_get_prices_from_bars",
        lambda requested: {ticker: 100.0 for ticker in requested},
    )
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id=f"order-{len(submitted)}", status="filled")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.full(len(tickers), 0.1), tickers=tickers)
    )

    assert len(result["orders"]) == 1
    assert len(submitted) == 1
    total_submitted_notional = sum(order.qty * 100.0 for order in submitted)
    assert total_submitted_notional <= 5000.0 + 1e-6


def test_buy_orders_are_capped_to_verified_buying_power(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 500.0, "portfolio_value": 10000.0,
        "buying_power": 500.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="buy-limited", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].qty == pytest.approx(5.0)


def test_zero_buying_power_still_allows_risk_reducing_sell(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 0.0, "portfolio_value": 10000.0,
        "buying_power": 0.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": 200.0, "qty": 2.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions)
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="sell-without-cash", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["AAPL"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].qty == pytest.approx(2.0)
    assert str(submitted[0].side).lower().endswith("sell")


def test_pending_risk_reduction_blocks_new_exposure_in_same_batch(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 45000.0, "portfolio_value": 50000.0,
        "buying_power": 50000.0, "equity": 50000.0,
        "account_data_fresh": True,
    })
    positions = {
        "A": {"market_value": 1000.0, "qty": 10.0},
        "B": {"market_value": 500.0, "qty": 5.0},
        "C": {"market_value": 3500.0, "qty": 35.0},
    }
    monkeypatch.setattr(executor, "get_positions", lambda: positions.copy())
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor, "_get_prices_from_bars", lambda tickers: {ticker: 100.0 for ticker in tickers}
    )
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id=f"order-{len(submitted)}", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.01, 0.02, 0.07]), tickers=["A", "B", "C"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].symbol == "A"
    assert str(submitted[0].side).lower().endswith("sell")


def test_positions_omitted_from_target_weights_are_closed(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 0.0, "portfolio_value": 10000.0,
        "buying_power": 0.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": 1000.0, "qty": 10.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions.copy())
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    requested = []
    monkeypatch.setattr(
        executor,
        "_get_prices_from_bars",
        lambda tickers: requested.extend(tickers) or {ticker: 100.0 for ticker in tickers},
    )
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="close-omitted", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["MSFT"])
    )

    # The omitted position is also re-quoted immediately before its close order.
    assert requested == ["MSFT", "AAPL", "AAPL"]
    assert len(result["orders"]) == 1
    assert submitted[0].symbol == "AAPL"
    assert submitted[0].qty == pytest.approx(10.0)
    assert str(submitted[0].side).lower().endswith("sell")


def test_execute_weights_returns_order_when_normal_metrics_export_fails(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    positions = {"AAPL": {"market_value": -500.0, "qty": -5.0}}
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: positions.copy())
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(
            id="normal-order-1", status="accepted",
            type=request.type, limit_price=getattr(request, "limit_price", None),
        )

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    # Baseline verification may replace the metrics instance; patch the
    # class method so the export failure remains injected on the active instance.
    monkeypatch.setattr(
        type(executor.metrics),
        "write_metrics_json",
        lambda _self, *args, **kwargs: (_ for _ in ()).throw(
            OSError("metrics disk unavailable")
        ),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["AAPL"])
    )

    assert len(submitted) == 1
    assert result["orders"][0]["order_id"] == "normal-order-1"
    assert result["metrics_export_error"] == "metrics disk unavailable"


def test_zero_buying_power_still_allows_short_cover(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 0.0, "portfolio_value": 10000.0,
        "buying_power": 0.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    positions = {"AAPL": {"market_value": -500.0, "qty": -5.0}}
    monkeypatch.setattr(executor, "get_positions", lambda: positions.copy())
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(
            id="cover-short", status="accepted",
            type=request.type, limit_price=getattr(request, "limit_price", None),
        )

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.0]), tickers=["AAPL"])
    )

    assert len(result["orders"]) == 1
    assert submitted[0].qty == pytest.approx(5.0)
    assert str(submitted[0].side).lower().endswith("buy")


def test_execute_weights_aborts_before_any_order_when_required_price_missing(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="unexpected", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)

    with pytest.raises(RuntimeError, match="valid prices unavailable for: MSFT"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1, 0.1]), tickers=["AAPL", "MSFT"])
        )

    assert submitted == []


@pytest.mark.parametrize(
    "invalid_weights, message",
    [
        (np.array([-0.1, 1.1]), "Negative target weights are unsupported"),
        (np.array([0.7, 0.7]), "gross allocation must not exceed 1"),
    ],
)
def test_execute_weights_rejects_invalid_target_weight_contract(
    alpaca_env, monkeypatch, invalid_weights, message
):
    executor = BrokerExecutor()
    broker_reads = []
    submitted = []
    monkeypatch.setattr(
        executor, "get_account_status",
        lambda: broker_reads.append(True) or {
            "cash": 10000.0, "portfolio_value": 10000.0,
            "buying_power": 10000.0, "equity": 10000.0,
            "account_data_fresh": True,
        },
    )
    monkeypatch.setattr(
        executor.trading_client, "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(ValueError, match=message):
        executor.execute_weights(
            PortfolioWeights(weights=invalid_weights, tickers=["AAPL", "MSFT"])
        )

    assert broker_reads == []
    assert submitted == []


def test_reserved_notional_fails_closed_when_active_order_cannot_be_priced(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    unknown_order = SimpleNamespace(
        status="accepted", qty="10", filled_qty="0",
        limit_price=None, notional=None, symbol="UNKNOWN",
    )

    with pytest.raises(RuntimeError, match="Cannot estimate exposure for active order"):
        executor._get_reserved_notional([unknown_order], prices={})

def test_reserved_notional_fails_closed_on_invalid_open_order_price(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    invalid_price_order = SimpleNamespace(
        status="accepted", qty="10", filled_qty="0",
        limit_price="nan", notional=None, symbol="AAPL",
    )

    with pytest.raises(RuntimeError, match="invalid limit_price"):
        executor._get_reserved_notional([invalid_price_order], prices={"AAPL": 100.0})

def test_reserved_notional_accepts_notional_order_without_quantity(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    notional_order = SimpleNamespace(
        status="accepted", qty=None, filled_qty=None,
        limit_price=None, notional="250.00", symbol="AAPL",
    )

    assert executor._get_reserved_notional([notional_order], prices={}) == pytest.approx(250.0)

def test_reserved_notional_keeps_full_exposure_for_partially_filled_order(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    partially_filled_order = SimpleNamespace(
        status="partially_filled", qty="10", filled_qty="4",
        limit_price=None, notional="1000", symbol="UNKNOWN",
    )

    # Position snapshots can lag partial fills. Reserve the original order
    # notional conservatively rather than assuming the fill is already in positions.
    assert executor._get_reserved_notional([partially_filled_order], prices={}) == pytest.approx(1000.0)


def test_reserved_notional_fails_closed_when_active_order_has_no_remaining_qty(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    inconsistent_order = SimpleNamespace(
        status="partially_filled", qty="10", filled_qty="10",
        limit_price="100", notional="1000", symbol="AAPL",
    )

    with pytest.raises(RuntimeError, match="no remaining quantity"):
        executor._get_reserved_notional([inconsistent_order], prices={})

def test_execute_weights_aborts_before_orders_if_open_order_exposure_unknown(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    submitted = []
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(
        executor, "_get_open_orders",
        lambda: [SimpleNamespace(
            status="accepted", qty="10", filled_qty="0",
            limit_price=None, notional=None, symbol="UNKNOWN",
        )],
    )
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {})
    monkeypatch.setattr(
        executor.trading_client, "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(RuntimeError, match="Cannot estimate exposure for active order"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []

def test_reserved_notional_fails_closed_when_filled_quantity_exceeds_order_quantity(
    alpaca_env,
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    impossible_order = SimpleNamespace(
        status="accepted", qty="1", filled_qty="2",
        limit_price="100", notional=None, symbol="AAPL",
    )

    with pytest.raises(RuntimeError, match="filled_qty exceeds qty"):
        executor._get_reserved_notional([impossible_order], prices={})


def test_execute_weights_preflights_quote_for_risk_forced_position_reduction(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 8000.0, "portfolio_value": 10000.0,
        "buying_power": 8000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(
        executor, "get_positions",
        lambda: {"AAPL": {"market_value": 2000.0, "qty": 20.0}},
    )
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="unexpected", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)

    with pytest.raises(RuntimeError, match="Cannot safely calculate exposure"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.2]), tickers=["AAPL"])
        )

    assert submitted == []


def test_get_positions_fails_closed_on_non_finite_broker_values(alpaca_env, monkeypatch):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(
        executor.trading_client,
        "get_all_positions",
        lambda: [SimpleNamespace(
            symbol="AAPL", qty="1", market_value="nan",
            avg_entry_price="100", unrealized_pl="0",
        )],
    )

    with pytest.raises(RuntimeError, match="Unable to retrieve broker positions"):
        executor.get_positions()


def test_explicit_drawdown_liquidation_bypasses_unknown_open_order_exposure(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    open_order = SimpleNamespace(
        id="open-unknown", status="accepted", qty="10", filled_qty="0",
        limit_price=None, notional=None, symbol="UNKNOWN",
    )
    liquidated = []
    submitted = []

    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [open_order])
    monkeypatch.setattr(
        executor, "_liquidate_all_positions",
        lambda orders: liquidated.extend(orders) or [{
            "ticker": "AAPL", "side": "close_position", "quantity": 2.0,
            "order_id": "close-1", "status": "accepted", "price": None,
            "timestamp": "2026-10-23T00:00:00",
        }],
    )
    monkeypatch.setattr(
        executor, "get_positions",
        lambda: (_ for _ in ()).throw(AssertionError("allocation positions gate must be bypassed")),
    )
    monkeypatch.setattr(
        executor, "_get_reserved_notional",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("unknown order exposure must not block explicit liquidation")
        ),
    )
    monkeypatch.setattr(executor.trading_client, "submit_order", lambda request: submitted.append(request))
    monkeypatch.setattr(executor, "_save_state", lambda: None)
    monkeypatch.setattr(executor.metrics, "get_all_metrics", lambda: {})
    monkeypatch.setattr(executor.metrics, "write_metrics_json", lambda *args, **kwargs: None)

    result = executor.execute_weights(PortfolioWeights(
        weights=np.array([0.0]), tickers=["AAPL"],
        metadata={
            "circuit_breaker_triggered": True,
            "liquidate_on_circuit_breaker": True,
        },
    ))

    assert liquidated == [open_order]
    assert result["circuit_breaker_triggered"] is True
    assert result["liquidation_requested"] is True
    assert result["orders"][0]["side"] == "close_position"
    assert submitted == []


def test_drawdown_without_explicit_liquidation_does_not_enter_emergency_path(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor()
    emergency_calls = []
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0, "portfolio_value": 10000.0,
        "buying_power": 10000.0, "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {})
    monkeypatch.setattr(executor, "_get_reserved_notional", lambda *args, **kwargs: 0.0)
    monkeypatch.setattr(executor, "_risk_gate", lambda *args: (10000.0, None))
    monkeypatch.setattr(executor, "_liquidate_all_positions", lambda orders: emergency_calls.append(orders))
    monkeypatch.setattr(executor, "_save_state", lambda: None)
    monkeypatch.setattr(executor.metrics, "get_all_metrics", lambda: {})
    monkeypatch.setattr(executor.metrics, "write_metrics_json", lambda *args, **kwargs: None)

    result = executor.execute_weights(PortfolioWeights(
        weights=np.array([0.0]), tickers=["AAPL"],
        metadata={
            "circuit_breaker_triggered": True,
            "liquidate_on_circuit_breaker": False,
        },
    ))

    assert result["circuit_breaker_triggered"] is True
    assert result["liquidation_requested"] is False
    assert emergency_calls == []



def test_emergency_liquidation_resumes_after_partial_close_without_duplicate_close(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "_save_state", lambda: None)
    first_close_order = SimpleNamespace(id="close-AAPL", status="accepted")

    class FakeTradingClient:
        def __init__(self):
            self.closed = []
            self.fail_msft_once = True

        def cancel_order_by_id(self, order_id):
            raise AssertionError("A recorded liquidation order must not be cancelled on retry")

        def get_all_positions(self):
            return [
                SimpleNamespace(symbol="AAPL", qty="3"),
                SimpleNamespace(symbol="MSFT", qty="2"),
            ]

        def close_position(self, symbol):
            self.closed.append(symbol)
            if symbol == "AAPL":
                return first_close_order
            if self.fail_msft_once:
                self.fail_msft_once = False
                raise RuntimeError("MSFT close failed")
            return SimpleNamespace(id="close-MSFT", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    with pytest.raises(RuntimeError, match="MSFT close failed"):
        executor._liquidate_all_positions([])

    assert executor.state["emergency_liquidation_pending"] == {"AAPL": "close-AAPL"}
    assert fake.closed == ["AAPL", "MSFT"]

    # On retry, the broker still reports AAPL's accepted close order as open.
    open_aapl_close = SimpleNamespace(id="close-AAPL", symbol="AAPL")
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [open_aapl_close])
    resumed = executor._liquidate_all_positions([open_aapl_close])

    # The MSFT close raised after submission began. Its outcome is ambiguous,
    # so the persisted unresolved intent must prevent an automatic duplicate.
    # Recovery requires explicit broker reconciliation before retrying MSFT.
    assert fake.closed == ["AAPL", "MSFT"]
    assert resumed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL"
    }
    assert executor.state["emergency_liquidation_unresolved"]["MSFT"][
        "reason"
    ] == "close_submission_outcome_unconfirmed"


def test_emergency_liquidation_aborts_if_broker_does_not_return_close_order_id(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def close_position(self, symbol):
            return SimpleNamespace(status="accepted")

    executor.trading_client = FakeTradingClient()
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    with pytest.raises(RuntimeError, match="manual reconciliation required"):
        executor._liquidate_all_positions([])


def test_emergency_liquidation_clears_terminal_pending_order_before_retrying_position(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-old"}
    monkeypatch.setattr(executor, "_save_state", lambda: None)
    fake = SimpleNamespace(
        cancelled=[],
        closed=[],
    )

    class FakeTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="canceled")

        def close_position(self, symbol):
            fake.closed.append(symbol)
            return SimpleNamespace(id="close-new", status="accepted")

    executor.trading_client = FakeTradingClient()
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    orders = executor._liquidate_all_positions([])

    assert fake.closed == ["AAPL"]
    assert orders[0]["order_id"] == "close-new"
    assert executor.state["emergency_liquidation_pending"] == {"AAPL": "close-new"}



def test_emergency_liquidation_keeps_pending_close_when_open_order_snapshot_lags(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-AAPL"}
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="accepted")

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    # The open-order snapshot temporarily omits a broker-accepted close order.
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    orders = executor._liquidate_all_positions([])

    assert orders == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL"
    }


def test_emergency_liquidation_save_state_failure_after_acceptance_does_not_duplicate_close(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    save_calls = []

    def fail_post_acceptance_save():
        save_calls.append(True)
        # First save persists the unresolved intent before submission; the
        # second save would persist the broker order ID after acceptance.
        if len(save_calls) == 2:
            raise OSError("state disk write failed")

    monkeypatch.setattr(executor, "_save_state", fail_post_acceptance_save)

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="accepted")

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="accepted-close-AAPL", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    # First call sees no order in the snapshot; broker accepts close, then
    # persistence fails. On retry, order lookup must protect against duplication.
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    with pytest.raises(OSError, match="state disk write failed"):
        executor._liquidate_all_positions([])

    assert fake.closed == ["AAPL"]
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "accepted-close-AAPL"
    }

    resumed = executor._liquidate_all_positions([])

    assert resumed == []
    assert fake.closed == ["AAPL"]
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "accepted-close-AAPL"
    }
    assert len(save_calls) >= 2



def test_filled_pending_close_is_preserved_while_position_snapshot_is_stale(
    alpaca_env,
):
    """Do not resubmit a close while the broker still reports the old position."""
    import json
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-filled"}
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            # Simulate the positions endpoint lagging behind the filled order.
            return [SimpleNamespace(symbol="AAPL", qty="2")]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="filled",
                qty="1",
                filled_qty="1",
            )

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    executor._get_open_orders = lambda: []

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-filled"
    }
    with open(executor.state_file, encoding="utf-8") as state_file:
        persisted = json.load(state_file)
    assert persisted["emergency_liquidation_pending"] == {
        "AAPL": "close-filled"
    }


def test_terminal_pending_liquidation_is_persisted_when_no_positions_remain(
    alpaca_env,
):
    import json
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-old"}
    executor._save_state()

    class FakeTradingClient:
        def get_all_positions(self):
            return []

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="filled",
                qty="1",
                filled_qty="1",
            )

    executor.trading_client = FakeTradingClient()
    executor._get_open_orders = lambda: []

    assert executor._liquidate_all_positions([]) == []
    assert executor.state["emergency_liquidation_pending"] == {}
    with open(executor.state_file, encoding="utf-8") as state_file:
        persisted = json.load(state_file)
    assert persisted["emergency_liquidation_pending"] == {}



def test_filled_pending_close_is_retained_until_position_snapshot_is_flat(
    alpaca_env,
):
    import json
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {
        "AAPL": "close-AAPL-filled"
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            # Simulate eventual consistency: the order is filled but the
            # positions endpoint still reports the pre-close quantity.
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="filled",
                qty="1",
                filled_qty="1",
            )

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    executor._get_open_orders = lambda: []

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL-filled"
    }
    with open(executor.state_file, encoding="utf-8") as state_file:
        persisted = json.load(state_file)
    assert persisted["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL-filled"
    }


@pytest.mark.parametrize(
    "broker_status",
    [
        "new",
        "accepted",
        "partially_filled",
        "pending_new",
        "pending_cancel",
        "pending_replace",
        "held",
        "unknown_future_status",
        "",
    ],
)
def test_emergency_liquidation_preserves_non_terminal_pending_orders(
    alpaca_env, broker_status
):
    """Unknown or non-terminal broker statuses must never trigger duplicate closes."""
    import json
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {
        "AAPL": "close-AAPL-existing"
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="2")]

        def get_order_by_id(self, order_id):
            assert order_id == "close-AAPL-existing"
            return SimpleNamespace(id=order_id, symbol="AAPL", status=broker_status)

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    executor._get_open_orders = lambda: []

    orders = executor._liquidate_all_positions([])

    assert orders == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL-existing"
    }
    with open(executor.state_file, encoding="utf-8") as state_file:
        persisted = json.load(state_file)
    assert persisted["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL-existing"
    }



@pytest.mark.parametrize("close_outcome", ["missing_order_id", "ambiguous_timeout"])
def test_unresolved_close_intent_survives_restart_without_duplicate_submission(
    alpaca_env, close_outcome
):
    from types import SimpleNamespace

    first_executor = BrokerExecutor()
    first_submissions = []

    class FirstTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def close_position(self, symbol):
            first_submissions.append(symbol)
            if close_outcome == "ambiguous_timeout":
                # Model a broker accepting the request while the response is lost.
                raise TimeoutError("response lost after broker acceptance")
            return SimpleNamespace(status="accepted")

    first_executor.trading_client = FirstTradingClient()
    def no_open_orders():
        return []

    first_executor._get_open_orders = no_open_orders

    expected_error = (
        "manual reconciliation required"
        if close_outcome == "missing_order_id"
        else "response lost after broker acceptance"
    )
    expected_exception = RuntimeError if close_outcome == "missing_order_id" else TimeoutError
    with pytest.raises(expected_exception, match=expected_error):
        first_executor._liquidate_all_positions([])

    assert first_submissions == ["AAPL"]
    assert first_executor.state["emergency_liquidation_unresolved"]["AAPL"][
        "reason"
    ] == "close_submission_outcome_unconfirmed"

    # Simulate a process restart: the next executor must load the persisted intent.
    resumed_executor = BrokerExecutor()
    resumed_submissions = []

    class ResumedTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def close_position(self, symbol):
            resumed_submissions.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    resumed_executor.trading_client = ResumedTradingClient()
    resumed_executor._get_open_orders = lambda: []

    assert resumed_executor.state["emergency_liquidation_unresolved"]["AAPL"]
    assert resumed_executor._liquidate_all_positions([]) == []
    assert resumed_submissions == []
    assert resumed_executor.state["emergency_liquidation_unresolved"]["AAPL"]



def test_emergency_filled_close_stays_pending_until_positions_confirm_flat(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def __init__(self):
            self.closed = []
            self.positions = [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_all_positions(self):
            return self.positions

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="filled",
                qty="1",
                filled_qty="1",
            )

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="close-AAPL", status="filled")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    first = executor._liquidate_all_positions([])
    assert first[0]["status"] == "filled"
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL"
    }
    assert fake.closed == ["AAPL"]

    # The next broker snapshot confirms the position is flat. The filled order
    # is reconciled and must not be submitted again.
    fake.positions = []
    second = executor._liquidate_all_positions([])
    assert second == []
    assert executor.state["emergency_liquidation_pending"] == {}
    assert fake.closed == ["AAPL"]



def test_unresolved_liquidation_reconciles_unique_accepted_broker_order(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            assert filter.symbols == ["AAPL"]
            return [SimpleNamespace(
                id="broker-close-1", symbol="AAPL", side="sell", qty="1",
                status="accepted", created_at=created_at + timedelta(seconds=1),
            )]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="accepted")

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "broker-close-1"
    }
    assert executor.state["emergency_liquidation_unresolved"] == {}



def test_unresolved_liquidation_reconciles_replacement_child_not_replaced_parent(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [
                SimpleNamespace(
                    id="old-close", symbol="AAPL", side="sell", qty="1",
                    status="replaced", replaced_by="replacement-close",
                    created_at=created_at + timedelta(seconds=1),
                ),
                SimpleNamespace(
                    id="replacement-close", symbol="AAPL", side="sell", qty="1",
                    status="accepted", replaces="old-close",
                    created_at=created_at + timedelta(seconds=2),
                ),
            ]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="accepted")

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "replacement-close"
    }
    assert executor.state["emergency_liquidation_unresolved"] == {}


def test_unresolved_replacement_child_requires_bidirectional_parent_link(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [
                SimpleNamespace(
                    id="old-close", symbol="AAPL", side="sell", qty="1",
                    status="replaced", replaced_by="replacement-close",
                    created_at=created_at + timedelta(seconds=1),
                ),
                # Same symbol, side, quantity and time, and the ID matches
                # replaced_by, but its replaces link points to another parent.
                SimpleNamespace(
                    id="replacement-close", symbol="AAPL", side="sell", qty="1",
                    status="accepted", replaces="different-parent",
                    created_at=created_at + timedelta(seconds=2),
                ),
            ]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_unresolved"]["AAPL"]
    assert executor.state.get("emergency_liquidation_pending", {}) == {}


def test_unresolved_replaced_order_without_visible_child_stays_fail_closed(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [
                SimpleNamespace(
                    id="old-close", symbol="AAPL", side="sell", qty="1",
                    status="replaced", replaced_by="replacement-not-in-history",
                    created_at=created_at + timedelta(seconds=1),
                )
            ]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_unresolved"]["AAPL"]
    assert executor.state.get("emergency_liquidation_pending", {}) == {}

def test_unresolved_liquidation_retries_only_after_unique_terminal_rejection(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []
            self.position_reads = 0

        def get_all_positions(self):
            self.position_reads += 1
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [SimpleNamespace(
                id="broker-close-rejected", symbol="AAPL", side="sell", qty="1",
                status="rejected", created_at=created_at + timedelta(seconds=1),
            )]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="rejected")

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="new-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    # First pass reconciles the ambiguous intent to a unique rejected order.
    # It must defer retry so the next pass can refresh broker positions.
    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_unresolved"] == {}
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "broker-close-rejected"
    }

    # The next pass verifies the terminal order and fresh position snapshot,
    # then retries exactly once against the remaining live position.
    result = executor._liquidate_all_positions([])

    assert fake.closed == ["AAPL"]
    assert result[0]["order_id"] == "new-close"
    assert executor.state["emergency_liquidation_unresolved"] == {}
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "new-close"
    }


@pytest.mark.parametrize("match_count", [0, 2])
def test_unresolved_liquidation_stays_blocked_without_unique_broker_match(
    alpaca_env, monkeypatch, match_count
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [
                SimpleNamespace(
                    id=f"candidate-{index}", symbol="AAPL", side="sell", qty="1",
                    status="accepted", created_at=created_at + timedelta(seconds=1),
                )
                for index in range(match_count)
            ]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_unresolved"]["AAPL"]
    assert executor.state.get("emergency_liquidation_pending", {}) == {}



def test_corrupt_persisted_broker_state_fails_closed_without_overwriting_file(
    alpaca_env
):
    from pathlib import Path

    state_path = Path("logs/execution/broker_state.json")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    original = '{"emergency_liquidation_pending": '
    state_path.write_text(original, encoding="utf-8")

    with pytest.raises(RuntimeError, match="refusing execution with unverified liquidation state"):
        BrokerExecutor()

    assert state_path.read_text(encoding="utf-8") == original


def test_state_write_replace_failure_preserves_previous_persisted_state(
    alpaca_env, monkeypatch
):
    import json
    import src.execution.broker_executor as broker_executor_module

    executor = BrokerExecutor()
    original = executor.state_file.read_text(encoding="utf-8")
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-accepted"}

    def fail_replace(source, destination):
        raise OSError("simulated atomic replace failure")

    monkeypatch.setattr(broker_executor_module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated atomic replace failure"):
        executor._save_state()

    assert executor.state_file.read_text(encoding="utf-8") == original
    assert list(executor.state_file.parent.glob(f".{executor.state_file.name}.*.tmp")) == []
    assert json.loads(original).get("emergency_liquidation_pending", {}) == {}


def test_partial_close_order_remains_pending_across_restart_and_repeated_reconciliation(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    first = BrokerExecutor()
    first.state["emergency_liquidation_pending"] = {"AAPL": "close-partial"}
    first._save_state()
    fake = SimpleNamespace(
        closed=[],
        get_all_positions=lambda: [SimpleNamespace(symbol="AAPL", qty="0.4")],
        get_order_by_id=lambda order_id: SimpleNamespace(
            id=order_id, symbol="AAPL", status="partially_filled"
        ),
        close_position=lambda symbol: pytest.fail(
            "Must not submit another close while the prior order is partially filled"
        ),
    )
    first.trading_client = fake
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])
    assert first._liquidate_all_positions([]) == []
    assert first.state["emergency_liquidation_pending"] == {
        "AAPL": "close-partial"
    }

    # Restart from disk and reconcile the same broker snapshot again.
    resumed = BrokerExecutor()
    resumed.trading_client = fake
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])
    assert resumed._liquidate_all_positions([]) == []
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "close-partial"
    }


def test_failed_pre_submission_state_write_never_sends_close_order(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    fake = SimpleNamespace(
        closed=[],
        get_all_positions=lambda: [SimpleNamespace(symbol="AAPL", qty="1")],
        close_position=lambda symbol: fake.closed.append(symbol),
    )
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor, "_save_state",
        lambda: (_ for _ in ()).throw(OSError("disk unavailable")),
    )

    with pytest.raises(OSError, match="disk unavailable"):
        executor._liquidate_all_positions([])

    assert fake.closed == []

def test_unresolved_liquidation_ignores_matching_order_outside_intent_time_window(
    alpaca_env, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    executor._save_state()

    class FakeTradingClient:
        def __init__(self):
            self.closed = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            assert filter.after == created_at - timedelta(seconds=5)
            assert filter.until == created_at + timedelta(minutes=5)
            # Same symbol, side, and quantity, but created well after the
            # intent's reconciliation window: this is not sufficient evidence.
            return [SimpleNamespace(
                id="unrelated-later-order",
                symbol="AAPL",
                side="sell",
                qty="1",
                status="accepted",
                created_at=created_at + timedelta(minutes=30),
            )]

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.closed == []
    assert executor.state["emergency_liquidation_unresolved"]["AAPL"]
    assert executor.state.get("emergency_liquidation_pending", {}) == {}



@pytest.mark.parametrize(
    ("broker_status", "positions", "expected_close_calls", "expected_pending"),
    [
        ("filled", [], [], {}),
        ("canceled", [("AAPL", "1")], ["AAPL"], {"AAPL": "new-close"}),
    ],
)
def test_liquidation_normalizes_enum_status_values(
    alpaca_env, monkeypatch, broker_status, positions, expected_close_calls, expected_pending
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "old-close"}
    executor._save_state()
    position_objects = [
        SimpleNamespace(symbol=symbol, qty=qty) for symbol, qty in positions
    ]

    class FakeTradingClient:
        def __init__(self):
            self.close_calls = []

        def get_all_positions(self):
            return position_objects

        def get_order_by_id(self, order_id):
            # Simulate an SDK string-valued Enum: str(status) need not equal status.value.
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status=SimpleNamespace(value=broker_status),
                qty="1",
                filled_qty="1" if broker_status == "filled" else "0",
            )

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(
                id="new-close", status=SimpleNamespace(value="accepted")
            )

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    result = executor._liquidate_all_positions([])

    assert fake.close_calls == expected_close_calls
    assert executor.state["emergency_liquidation_pending"] == expected_pending
    if expected_close_calls:
        assert result[0]["status"] == "accepted"

def test_filled_close_uses_fresh_positions_snapshot_before_clearing_pending(
    alpaca_env, monkeypatch
):
    """A stale empty snapshot must not clear a filled close while residual qty remains."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-filled"}
    executor._save_state()
    snapshots = [
        [],
        [SimpleNamespace(symbol="AAPL", qty="0.25")],
    ]

    class FakeTradingClient:
        def __init__(self):
            self.position_calls = 0
            self.close_calls = []

        def get_all_positions(self):
            snapshot = snapshots[self.position_calls]
            self.position_calls += 1
            return snapshot

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="filled",
                qty="1",
                filled_qty="1",
            )

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    assert executor._liquidate_all_positions([]) == []
    assert fake.position_calls == 2
    assert fake.close_calls == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-filled"
    }


def test_canceled_partial_close_refreshes_residual_position_before_retry(
    alpaca_env, monkeypatch
):
    """A stale flat snapshot must not suppress a retry for a real residual position."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-partial-canceled"}
    executor._save_state()
    snapshots = [
        [],
        [SimpleNamespace(symbol="AAPL", qty="0.4")],
        # Post-close refresh: the symbol was already processed this cycle.
        [SimpleNamespace(symbol="AAPL", qty="0.4")],
    ]

    class FakeTradingClient:
        def __init__(self):
            self.position_calls = 0
            self.close_calls = []

        def get_all_positions(self):
            snapshot = snapshots[self.position_calls]
            self.position_calls += 1
            return snapshot

        def get_order_by_id(self, order_id):
            return SimpleNamespace(
                id=order_id, symbol="AAPL", status="canceled", filled_qty="0.6", qty="1"
            )

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(id="residual-close", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    result = executor._liquidate_all_positions([])

    assert fake.position_calls == 3
    assert fake.close_calls == ["AAPL"]
    assert result[0]["order_id"] == "residual-close"
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "residual-close"
    }


def test_unresolved_canceled_partial_close_refreshes_positions_before_retry(
    alpaca_env, monkeypatch
):
    """Do not retry against a stale pre-fill quantity after reconciling canceled history."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    first = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    first.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    first._save_state()

    class FirstTradingClient:
        def __init__(self):
            self.close_calls = []

        def get_all_positions(self):
            # Stale snapshot still reports the original quantity after a partial fill.
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            return [SimpleNamespace(
                id="broker-close-canceled",
                symbol="AAPL",
                side="sell",
                qty="1",
                status="canceled",
                filled_qty="0.6",
                created_at=created_at + timedelta(seconds=1),
            )]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="canceled")

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            pytest.fail("Must defer retry until a fresh position snapshot is available")

    first_client = FirstTradingClient()
    first.trading_client = first_client
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])

    assert first._liquidate_all_positions([]) == []
    assert first_client.close_calls == []
    assert first.state["emergency_liquidation_unresolved"] == {}
    assert first.state["emergency_liquidation_pending"] == {
        "AAPL": "broker-close-canceled"
    }

    # On the next pass/restart, the broker's residual quantity is authoritative.
    resumed = BrokerExecutor()
    resumed_client_calls = []

    class ResumedTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="0.4")]

        def get_order_by_id(self, order_id):
            return SimpleNamespace(id=order_id, symbol="AAPL", status="canceled")

        def close_position(self, symbol):
            resumed_client_calls.append(symbol)
            return SimpleNamespace(id="residual-close", status="accepted")

    resumed.trading_client = ResumedTradingClient()
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])

    result = resumed._liquidate_all_positions([])

    assert resumed_client_calls == ["AAPL"]
    assert result[0]["quantity"] == pytest.approx(0.4)
    assert result[0]["order_id"] == "residual-close"
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "residual-close"
    }


def test_direct_terminal_partial_close_refreshes_residual_after_restart(
    alpaca_env, monkeypatch
):
    """A terminal response may include partial fills; reconcile persisted ID before retry."""
    from types import SimpleNamespace

    first = BrokerExecutor()
    submissions = []

    class FakeTradingClient:
        def __init__(self):
            self.position_reads = 0

        def get_all_positions(self):
            self.position_reads += 1
            if self.position_reads <= 2:
                # The initial snapshot and first reconciliation snapshot are stale.
                return [SimpleNamespace(symbol="AAPL", qty="1")]
            return [SimpleNamespace(symbol="AAPL", qty="0.4")]

        def close_position(self, symbol):
            submissions.append(symbol)
            if len(submissions) == 1:
                return SimpleNamespace(id="close-partial-canceled", status="canceled")
            return SimpleNamespace(id="close-residual", status="accepted")

        def get_order_by_id(self, order_id):
            assert order_id == "close-partial-canceled"
            return SimpleNamespace(id=order_id, symbol="AAPL", status="canceled")

    fake = FakeTradingClient()
    first.trading_client = fake
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])

    first_result = first._liquidate_all_positions([])
    assert first_result[0]["order_id"] == "close-partial-canceled"
    assert first.state["emergency_liquidation_pending"] == {
        "AAPL": "close-partial-canceled"
    }
    assert submissions == ["AAPL"]

    # Simulate process restart: the terminal order ID must survive on disk.
    resumed = BrokerExecutor()
    resumed.trading_client = fake
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])

    second_result = resumed._liquidate_all_positions([])
    assert second_result[0]["order_id"] == "close-residual"
    assert submissions == ["AAPL", "AAPL"]
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "close-residual"
    }



def test_pending_close_order_lookup_timeout_survives_restart_without_duplicate(
    alpaca_env, monkeypatch
):
    """A transient order-status timeout must retain the persisted close ID."""
    from types import SimpleNamespace

    first = BrokerExecutor()
    first.state["emergency_liquidation_pending"] = {"AAPL": "close-timeout"}
    first._save_state()

    class FirstTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            raise TimeoutError("order status endpoint timed out")

        def close_position(self, symbol):
            pytest.fail("Must not resubmit while prior order status is unknown")

    first.trading_client = FirstTradingClient()
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])
    assert first._liquidate_all_positions([]) == []
    assert first.state["emergency_liquidation_pending"] == {
        "AAPL": "close-timeout"
    }

    # Restart from disk and repeat the transient failure.
    resumed = BrokerExecutor()
    resumed_calls = []

    class ResumedTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            raise TimeoutError("order status endpoint still timed out")

        def close_position(self, symbol):
            resumed_calls.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    resumed.trading_client = ResumedTradingClient()
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])
    assert resumed._liquidate_all_positions([]) == []
    assert resumed_calls == []
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "close-timeout"
    }


def test_unresolved_history_timeout_preserves_intent_across_restart(
    alpaca_env, monkeypatch
):
    """Unavailable broker history is not evidence that a close was never accepted."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    first = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    first.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    first._save_state()

    class FirstTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            raise TimeoutError("broker order history timed out")

        def close_position(self, symbol):
            pytest.fail("Must not retry when order history cannot be reconciled")

    first.trading_client = FirstTradingClient()
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])
    assert first._liquidate_all_positions([]) == []
    assert first.state["emergency_liquidation_unresolved"]["AAPL"]

    resumed = BrokerExecutor()
    resumed_calls = []

    class ResumedTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, filter):
            raise TimeoutError("broker order history still timed out")

        def close_position(self, symbol):
            resumed_calls.append(symbol)
            return SimpleNamespace(id="duplicate-close", status="accepted")

    resumed.trading_client = ResumedTradingClient()
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])
    assert resumed._liquidate_all_positions([]) == []
    assert resumed_calls == []
    assert resumed.state["emergency_liquidation_unresolved"]["AAPL"]


@pytest.mark.parametrize("status", ["done_for_day", "suspended", "replaced"])
def test_emergency_liquidation_keeps_nonterminal_or_replaced_close_order_pending(
    alpaca_env, monkeypatch, status
):
    """Uncertain close statuses must not permit a duplicate liquidation order."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {"AAPL": "close-existing"}
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_order_by_id(self, order_id):
            assert order_id == "close-existing"
            return SimpleNamespace(id=order_id, symbol="AAPL", status=status)

        def close_position(self, symbol):
            pytest.fail(
                "Must not submit a duplicate close while the previous order can still execute"
            )

    executor.trading_client = FakeTradingClient()
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])

    orders = executor._liquidate_all_positions([])

    assert orders == []
    assert executor.state["emergency_liquidation_pending"] == {
        "AAPL": "close-existing"
    }


@pytest.mark.parametrize("status", ["done_for_day", "suspended", "replaced"])
def test_uncertain_order_status_still_reserves_remaining_exposure(
    alpaca_env, status
):
    """Potentially executable orders must not be excluded from exposure estimates."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    order = SimpleNamespace(
        status=status,
        qty="2",
        filled_qty="0",
        limit_price="10",
        symbol="AAPL",
    )

    assert executor._estimate_order_notional(order) == pytest.approx(20.0)




def test_account_status_persists_separate_verified_equity_and_portfolio_value(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)
    executor.trading_client = SimpleNamespace(get_account=lambda: SimpleNamespace(
        cash="900.0",
        portfolio_value="1200.0",
        buying_power="700.0",
        equity="1100.0",
        daytrade_count=0,
        status="ACTIVE",
        trading_blocked=False,
    ))

    account = executor.get_account_status()

    assert account["account_data_fresh"] is True
    assert account["account_data_source"] == "alpaca_account"
    assert account["portfolio_value"] == pytest.approx(1200.0)
    assert account["equity"] == pytest.approx(1100.0)
    assert executor.state["last_verified_portfolio_value"] == pytest.approx(1200.0)
    assert executor.state["last_verified_equity"] == pytest.approx(1100.0)
    assert executor.state["portfolio_value_source"] == "alpaca_account"
    assert executor.state["equity_source"] == "alpaca_account"
    assert executor.state["account_snapshot_at"] == account["account_snapshot_at"]


def test_account_status_missing_current_id_discards_persisted_identity_for_peak_provenance(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state.update({
        "account_id": "account-A",
        "account_mode": "paper",
        "risk_peak_portfolio_value": 500000.0,
        "risk_peak_equity_source": "alpaca_account",
        "risk_peak_account_mode": "paper",
        "risk_peak_account_id": "account-A",
        "peak_equity": 500000.0,
        "peak_equity_source": "verified_account",
        "peak_equity_account_mode": "paper",
        "peak_equity_account_id": "account-A",
        "equity_history": [500000.0, 510000.0],
        "metrics_baseline_source": "verified_account",
        "metrics_account_mode": "paper",
        "metrics_account_id": "account-A",
    })
    executor.trading_client = SimpleNamespace(get_account=lambda: SimpleNamespace(
        cash="900.0",
        portfolio_value="90000.0",
        buying_power="700.0",
        equity="90000.0",
        daytrade_count=0,
        status="ACTIVE",
        trading_blocked=False,
        id=None,
    ))

    account = executor.get_account_status()

    assert account["account_data_fresh"] is True
    assert account["account_id"] is None
    # Keep the last known ID for detecting a later account switch, but never use it
    # as proof that this snapshot's account identity was verified.
    assert executor.state["account_id"] == "account-A"
    assert executor._current_account_identity_verified is False
    assert executor.state["metrics_account_id"] is None
    assert executor.state["equity_history"] == [90000.0]
    assert executor.metrics.equity_curve == [90000.0]
    assert executor._get_peak_equity(90000.0) == pytest.approx(90000.0)
    executor._update_peak_equity(90000.0)
    assert executor.state["risk_peak_account_id"] is None
    assert executor.state["peak_equity_account_id"] is None

    # Any further metrics written without identity remain unlinked.
    executor._ensure_verified_metrics_baseline(90000.0)
    executor.metrics.update(91000.0)
    executor._persist_metrics_history()
    assert executor.state["metrics_account_id"] is None
    assert executor.state["equity_history"] == [90000.0, 91000.0]

    # A later identified snapshot must not inherit peaks or metrics observed
    # while the current account identity was unavailable.
    executor._current_account_identity_verified = True
    assert executor._get_peak_equity(85000.0) == pytest.approx(85000.0)
    executor._ensure_verified_metrics_baseline(85000.0)
    assert executor.metrics.equity_curve == [85000.0]
    assert executor.state["metrics_account_id"] == "account-A"


def test_account_status_never_returns_configured_capital_as_fresh_after_api_failure(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)

    def fail():
        raise ConnectionError("broker unavailable")

    executor.trading_client = SimpleNamespace(get_account=fail)
    account = executor.get_account_status()

    assert account["account_data_fresh"] is False
    assert account["portfolio_value"] is None
    assert account["equity"] is None
    assert account["cash"] is None
    assert account["buying_power"] is None
    assert executor.state["last_verified_equity"] is None
    assert executor.state["portfolio_value_source"] == "configured_initial_capital"


def test_execute_weights_sizes_orders_from_verified_equity_not_portfolio_value(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state["risk_peak_portfolio_value"] = 10000.0
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 20000.0,
        "buying_power": 20000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_snapshot_at": "2026-10-24T12:00:00+00:00",
        "account_data_source": "alpaca_account",
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="equity-sized-order", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert len(submitted) == 1
    assert submitted[0].qty == pytest.approx(10.0)
    assert result["portfolio_value"] == pytest.approx(20000.0)
    assert result["equity"] == pytest.approx(10000.0)
    assert executor.state["equity_history"][0] == pytest.approx(10000.0)


def test_metrics_history_restores_from_persisted_verified_equity(alpaca_env):
    import json

    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state["account_id"] = "account-A"
    # This unit test models a current broker snapshot with verified account identity.
    executor._current_account_identity_verified = True
    executor._ensure_verified_metrics_baseline(12345.0)
    executor.metrics.update(12400.0)
    executor._persist_metrics_history()

    with open(executor.state_file, encoding="utf-8") as state_file:
        saved = json.load(state_file)
    assert saved["metrics_baseline_source"] == "verified_account"
    assert saved["equity_history"] == pytest.approx([12345.0, 12400.0])

    restored = BrokerExecutor(initial_capital=500000.0)
    assert restored.metrics.equity_curve == pytest.approx([12345.0, 12400.0])
    assert restored.state["account_data_fresh"] is False


@pytest.mark.parametrize(
    ("account_id", "metrics_account_id"),
    [
        ("account-A", None),
        (None, "account-A"),
        (None, None),
    ],
)
def test_metrics_history_is_discarded_without_complete_account_identity(
    alpaca_env, account_id, metrics_account_id
):
    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state.update({
        "account_id": account_id,
        "metrics_account_mode": "paper",
        "metrics_account_id": metrics_account_id,
        "metrics_baseline_source": "verified_account",
        "equity_history": [12345.0, 12400.0],
    })
    executor._save_state()

    restored = BrokerExecutor(initial_capital=500000.0)

    assert restored.state["equity_history"] == []
    assert "metrics_baseline_source" not in restored.state
    assert restored.metrics.equity_curve == [500000.0]


def test_drawdown_breaker_does_not_liquidate_without_explicit_request(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(initial_capital=10000.0)
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 5000.0,
        "portfolio_value": 10000.0,
        "buying_power": 5000.0,
        "equity": 8000.0,
        "account_data_fresh": True,
        "account_snapshot_at": "2026-10-24T10:00:00+00:00",
    })
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor, "get_positions",
        lambda: pytest.fail("Non-liquidating circuit breaker must not rebalance positions"),
    )
    monkeypatch.setattr(
        executor, "_get_prices_from_bars",
        lambda tickers: pytest.fail("Non-liquidating circuit breaker must not fetch prices"),
    )

    result = executor.execute_weights(PortfolioWeights(
        weights=np.array([0.0]),
        tickers=["AAPL"],
        metadata={
            "circuit_breaker_triggered": True,
            "liquidate_on_circuit_breaker": False,
        },
    ))

    assert result["orders"] == []
    assert result["circuit_breaker_triggered"] is True
    assert result["liquidation_requested"] is False
    assert result["account_data_fresh"] is True


def test_persisted_state_refuses_to_mix_paper_and_live_account_modes(alpaca_env):
    executor = BrokerExecutor(paper_trading=True)
    executor.state["account_mode"] = "live"
    executor._save_state()

    with pytest.raises(RuntimeError, match="Unable to load persisted broker state"):
        BrokerExecutor(paper_trading=True)


def test_account_status_refuses_a_different_broker_account_id(alpaca_env):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    executor.state["account_id"] = "account-A"
    executor.trading_client = SimpleNamespace(get_account=lambda: SimpleNamespace(
        id="account-B",
        cash="900.0",
        portfolio_value="1200.0",
        buying_power="700.0",
        equity="1100.0",
        daytrade_count=0,
        status="ACTIVE",
        trading_blocked=False,
    ))

    account = executor.get_account_status()

    assert account["account_data_fresh"] is False
    assert account["equity"] is None
    assert executor.state["account_id"] == "account-A"


def test_account_api_failure_marks_persisted_snapshot_stale_after_prior_success(alpaca_env):
    import json
    from types import SimpleNamespace

    executor = BrokerExecutor()
    calls = {"count": 0}

    def get_account():
        calls["count"] += 1
        if calls["count"] > 1:
            raise ConnectionError("broker temporarily unavailable")
        return SimpleNamespace(
            cash="900.0",
            portfolio_value="1200.0",
            buying_power="700.0",
            equity="1100.0",
            daytrade_count=0,
            status="ACTIVE",
        trading_blocked=False,
        )

    executor.trading_client = SimpleNamespace(get_account=get_account)
    assert executor.get_account_status()["account_data_fresh"] is True
    stale = executor.get_account_status()

    with open(executor.state_file, encoding="utf-8") as state_file:
        saved = json.load(state_file)
    assert stale["account_data_fresh"] is False
    assert saved["account_data_fresh"] is False
    assert saved["last_verified_equity"] == pytest.approx(1100.0)


def test_drawdown_baseline_never_falls_back_to_configured_initial_capital(alpaca_env):
    executor = BrokerExecutor(initial_capital=500000.0)

    with pytest.raises(RuntimeError, match="without verified account equity"):
        executor._get_peak_equity()

    executor.state["last_verified_equity"] = 12345.0
    executor.state["equity_source"] = "alpaca_account"
    assert executor._get_peak_equity() == pytest.approx(12345.0)


def test_drawdown_peak_requires_matching_account_provenance(alpaca_env):
    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state.update({
        "account_id": "account-B",
        "risk_peak_portfolio_value": 500000.0,
        "risk_peak_equity_source": "alpaca_account",
        "risk_peak_account_mode": "paper",
        "risk_peak_account_id": "account-A",
        "peak_equity": 500000.0,
        "peak_equity_source": "verified_account",
        "peak_equity_account_mode": "paper",
        "peak_equity_account_id": "account-A",
    })
    executor._current_account_identity_verified = True

    executor._update_peak_equity(90000.0)

    assert executor.state["risk_peak_portfolio_value"] == pytest.approx(90000.0)
    assert executor.state["risk_peak_account_id"] == "account-B"


@pytest.mark.parametrize(
    ("account_id", "risk_peak_account_id", "legacy_peak_account_id"),
    [
        (None, "account-A", "account-A"),
        ("account-A", None, "account-A"),
        ("account-A", "account-A", None),
        (None, None, None),
    ],
)
def test_drawdown_peak_uses_only_complete_matching_account_identity(
    alpaca_env, account_id, risk_peak_account_id, legacy_peak_account_id
):
    executor = BrokerExecutor(initial_capital=500000.0)
    executor.state.update({
        "account_id": account_id,
        "account_mode": "paper",
        "risk_peak_portfolio_value": 500000.0,
        "risk_peak_equity_source": "alpaca_account",
        "risk_peak_account_mode": "paper",
        "risk_peak_account_id": risk_peak_account_id,
        "peak_equity": 500000.0,
        "peak_equity_source": "verified_account",
        "peak_equity_account_mode": "paper",
        "peak_equity_account_id": legacy_peak_account_id,
    })

    executor._current_account_identity_verified = bool(account_id)

    executor._update_peak_equity(90000.0)

    # A valid saved peak may be used even if the other (legacy/current) copy
    # has incomplete provenance. Re-anchor only when no saved peak is trusted.
    expected_peak = 90000.0 if not account_id or (
        not (risk_peak_account_id == account_id and legacy_peak_account_id == account_id)
        and risk_peak_account_id is None and legacy_peak_account_id is None
    ) else 500000.0
    assert executor.state["risk_peak_portfolio_value"] == pytest.approx(expected_peak)
    assert executor.state["peak_equity"] == pytest.approx(expected_peak)


def test_execute_weights_metrics_use_post_execution_equity_without_duplicate_baseline(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)
    snapshots = iter([
        {
            "cash": 10000.0, "portfolio_value": 20000.0, "buying_power": 20000.0,
            "equity": 10000.0, "account_data_fresh": True,
            "account_snapshot_at": "2026-10-24T12:00:00+00:00",
            "account_data_source": "alpaca_account",
        },
        {
            "cash": 10000.0, "portfolio_value": 20000.0, "buying_power": 20000.0,
            "equity": 10000.0, "account_data_fresh": True,
            "account_snapshot_at": "2026-10-24T12:00:30+00:00",
            "account_data_source": "alpaca_account",
        },
        {
            "cash": 9800.0, "portfolio_value": 19800.0, "buying_power": 19800.0,
            "equity": 9800.0, "account_data_fresh": True,
            "account_snapshot_at": "2026-10-24T12:01:00+00:00",
            "account_data_source": "alpaca_account",
        },
    ])
    monkeypatch.setattr(executor, "get_account_status", lambda: next(snapshots))
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    monkeypatch.setattr(
        executor.trading_client, "submit_order",
        lambda request: SimpleNamespace(id="post-equity-order", status="accepted"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert result["pre_execution_equity"] == pytest.approx(10000.0)
    assert result["equity"] == pytest.approx(9800.0)
    assert result["metrics_equity"] == pytest.approx(9800.0)
    assert result["account_data_fresh"] is True
    assert executor.state["equity_history"] == pytest.approx([10000.0, 9800.0])


def test_execute_weights_does_not_append_metrics_when_post_snapshot_is_stale(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor(initial_capital=500000.0)
    snapshots = iter([
        {
            "cash": 10000.0, "portfolio_value": 20000.0, "buying_power": 20000.0,
            "equity": 10000.0, "account_data_fresh": True,
            "account_snapshot_at": "2026-10-24T12:00:00+00:00",
            "account_data_source": "alpaca_account",
        },
        {
            "cash": 10000.0, "portfolio_value": 20000.0, "buying_power": 20000.0,
            "equity": 10000.0, "account_data_fresh": True,
            "account_snapshot_at": "2026-10-24T12:00:30+00:00",
            "account_data_source": "alpaca_account",
        },
        {
            "cash": None, "portfolio_value": None, "buying_power": None,
            "equity": None, "account_data_fresh": False,
            "account_snapshot_at": None, "account_data_source": None,
        },
    ])
    monkeypatch.setattr(executor, "get_account_status", lambda: next(snapshots))
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})
    monkeypatch.setattr(
        executor.trading_client, "submit_order",
        lambda request: SimpleNamespace(id="post-equity-stale-order", status="accepted"),
    )

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert result["account_data_fresh"] is False
    assert result["equity"] is None
    assert "metrics_refresh_error" in result
    assert executor.state["equity_history"] == pytest.approx([10000.0])


def test_broker_state_round_trip_preserves_order_record(alpaca_env):
    executor = BrokerExecutor(paper_trading=True)
    expected = {
        "client_order_id": "stmaa-btc-e2e-singleton",
        "broker_order_id": "paper-order-123",
        "symbol": "BTC/USD",
        "side": "buy",
        "notional_usd": "10.00",
        "status": "filled",
        "filled_qty": "0.0001",
        "filled_avg_price": "100000.00",
    }
    executor.state["btc_paper_e2e_order"] = expected.copy()
    executor._save_state()

    restored = BrokerExecutor(paper_trading=True)

    assert restored.state["btc_paper_e2e_order"] == expected
    assert restored.state["account_mode"] == "paper"


def test_broker_state_round_trip_fails_closed_for_corrupt_json(alpaca_env):
    executor = BrokerExecutor(paper_trading=True)
    executor.state_file.write_text("{not-valid-json", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Unable to load persisted broker state"):
        BrokerExecutor(paper_trading=True)


def test_broker_state_round_trip_fails_closed_when_state_missing_after_initialization(
    alpaca_env,
):
    executor = BrokerExecutor(paper_trading=True)
    executor.state_file.unlink()

    # A fresh executor initializes a missing state file; it must not falsely
    # claim an order record was restored from the missing file.
    restored = BrokerExecutor(paper_trading=True)
    assert "btc_paper_e2e_order" not in restored.state



def test_persisted_liquidation_state_rejects_pending_and_unresolved_overlap(
    alpaca_env,
):
    """A symbol cannot have both a broker order ID and an ambiguous intent."""
    import json

    executor = BrokerExecutor()
    executor.state["emergency_liquidation_pending"] = {
        "AAPL": "close-order-123",
    }
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": "2026-10-26T12:00:00+00:00",
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        },
    }
    executor._save_state()
    persisted_before = executor.state_file.read_text(encoding="utf-8")

    with pytest.raises(
        RuntimeError,
        match="Unable to load persisted broker state; refusing execution",
    ):
        BrokerExecutor()

    assert executor.state_file.read_text(encoding="utf-8") == persisted_before
    saved = json.loads(persisted_before)
    assert "AAPL" in saved["emergency_liquidation_pending"]
    assert "AAPL" in saved["emergency_liquidation_unresolved"]


def test_stale_positions_with_partial_fill_reserves_full_order_exposure(
    alpaca_env, monkeypatch
):
    """Do not understate gross exposure while a fill may be absent from positions."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    submitted = []
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    # Simulate an eventually consistent positions endpoint that has not yet
    # reflected the fill on MSFT.
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    partial_order = SimpleNamespace(
        id="partial-msft",
        symbol="MSFT",
        status="partially_filled",
        qty="10",
        filled_qty="4",
        limit_price=None,
        notional="6000",
    )
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [partial_order])
    monkeypatch.setattr(
        executor, "_get_prices_from_bars",
        lambda tickers: {"AAPL": 100.0, "MSFT": 600.0},
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    # Reserving only the 60% unfilled remainder would leave room for a new buy;
    # reserving the full active order blocks that extra exposure until reconciled.
    assert submitted == []


@pytest.mark.parametrize(
    "quote_time, expected",
    [
        (lambda now: now - timedelta(minutes=10), {}),
        (lambda now: now + timedelta(minutes=2), {}),
        (lambda now: None, {}),
        (lambda now: now - timedelta(seconds=20), {"AAPL": 100.0}),
    ],
)
def test_price_preflight_rejects_stale_future_or_untimestamped_quotes(
    alpaca_env, monkeypatch, quote_time, expected
):
    executor = BrokerExecutor()
    now = datetime.now(timezone.utc)
    timestamp = quote_time(now)
    quote = {
        "price": 100.0,
        "timestamp": timestamp.isoformat() if timestamp else None,
        "spread_pct": 0.2,
    }
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {"AAPL": quote},
    )

    assert executor._get_prices_from_bars(["AAPL"]) == expected


def test_execute_weights_blocks_new_position_when_quote_is_stale(
    alpaca_env, monkeypatch
):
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
    stale_timestamp = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {
            ticker: {"price": 100.0, "timestamp": stale_timestamp, "spread_pct": 0.2}
            for ticker in tickers
        },
    )
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(RuntimeError, match="valid prices unavailable for: AAPL"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []



@pytest.mark.parametrize(
    ("second_price", "second_age_minutes", "error"),
    [
        (100.0, 10, "Cannot verify a fresh market quote for AAPL immediately before submission"),
    ],
)
def test_execute_weights_rejects_stale_quote_after_broker_preflight(
    alpaca_env, monkeypatch, second_price, second_age_minutes, error
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    account = {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_id": "account-A",
        "account_identity_verified": True,
        "account_snapshot_at": datetime.now(timezone.utc).isoformat(),
    }
    monkeypatch.setattr(executor, "get_account_status", lambda: dict(account))
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "reconcile_corporate_actions", lambda *args, **kwargs: {})
    now = datetime.now(timezone.utc)
    quote_reads = {"count": 0}

    def latest_quotes(tickers, feed=None):
        quote_reads["count"] += 1
        if quote_reads["count"] == 1:
            price = 100.0
            timestamp = now
        else:
            price = second_price
            timestamp = now - timedelta(minutes=second_age_minutes)
        return {
            ticker: {
                "price": price,
                "timestamp": timestamp.isoformat(),
                "spread_pct": 0.2,
            }
            for ticker in tickers
        }

    monkeypatch.setattr(executor.alpaca_feed, "get_latest_quotes", latest_quotes)
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request) or SimpleNamespace(
            id="must-not-submit", status="accepted"
        ),
    )

    with pytest.raises(RuntimeError, match=error):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert quote_reads["count"] == 2
    assert submitted == []


def test_execute_weights_accepts_fresh_price_drift_and_resizes_quantity(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    account = {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_id": "account-A",
        "account_identity_verified": True,
        "account_snapshot_at": datetime.now(timezone.utc).isoformat(),
    }
    monkeypatch.setattr(executor, "get_account_status", lambda: dict(account))
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "reconcile_corporate_actions", lambda *args, **kwargs: {})
    now = datetime.now(timezone.utc)
    quote_reads = {"count": 0}

    def latest_quotes(tickers, feed=None):
        quote_reads["count"] += 1
        price = 346.0 if quote_reads["count"] == 1 else 347.325
        return {
            ticker: {
                "price": price,
                "timestamp": now.isoformat(),
                "spread_pct": 0.2,
            }
            for ticker in tickers
        }

    monkeypatch.setattr(executor.alpaca_feed, "get_latest_quotes", latest_quotes)
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(
            id="accepted-drift-order",
            status="accepted",
            type="limit",
            limit_price=347.32,
        )

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)
    result = executor.execute_single_buy("AAPL", 10.0)

    assert quote_reads["count"] == 2
    assert len(submitted) == 1
    assert submitted[0].limit_price == 347.32
    assert submitted[0].qty == 0.028791
    assert submitted[0].qty * submitted[0].limit_price <= 10.0
    assert result["orders"][0]["price"] == 347.32


def test_open_order_snapshot_api_failure_blocks_before_market_data_or_submission(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor()
    market_reads = []
    submitted = []

    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(
        executor.trading_client,
        "get_orders",
        lambda **kwargs: (_ for _ in ()).throw(TimeoutError("broker order endpoint timeout")),
    )
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: market_reads.append(tickers) or {},
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(
        RuntimeError,
        match="Unable to retrieve or validate broker open orders",
    ):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert market_reads == []
    assert submitted == []


def test_market_data_provider_exception_blocks_new_position(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor()
    submitted = []

    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: (_ for _ in ()).throw(TimeoutError("market data endpoint timeout")),
    )
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(RuntimeError, match="valid prices unavailable for: AAPL"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []


def test_multisymbol_preflight_blocks_all_orders_if_one_required_quote_is_stale(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor()
    now = datetime.now(timezone.utc)
    fresh_timestamp = now.isoformat()
    stale_timestamp = (now - timedelta(minutes=10)).isoformat()
    submitted = []

    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {
            "AAPL": {"price": 100.0, "timestamp": fresh_timestamp, "spread_pct": 0.2},
            "MSFT": {"price": 200.0, "timestamp": stale_timestamp, "spread_pct": 0.2},
        },
    )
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
            PortfolioWeights(weights=np.array([0.1, 0.1]), tickers=["AAPL", "MSFT"])
        )

    # Preflight must validate the whole rebalance before submitting even the
    # AAPL order backed by a fresh quote.
    assert submitted == []



def test_ambiguous_submission_survives_restart_and_blocks_duplicate_order(
    alpaca_env, monkeypatch
):
    """A submit timeout plus lookup timeout must never trigger a second order."""
    executor = BrokerExecutor(paper_trading=True)
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_snapshot_at": "2026-10-29T12:00:00+00:00",
        "account_data_source": "alpaca_account",
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})

    submitted = []

    def ambiguous_submit(request):
        submitted.append(request)
        # The broker may have accepted the request despite the client timeout.
        raise TimeoutError("submit response timed out after possible broker acceptance")

    monkeypatch.setattr(executor.trading_client, "submit_order", ambiguous_submit)

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert len(submitted) == 1
    assert result["orders"][0]["status"] == "unresolved"
    persisted = executor.state_file.read_text(encoding="utf-8")
    assert "submission_outcome_unconfirmed" in persisted
    client_order_id = executor.state["order_submission_unresolved"]["AAPL"]["client_order_id"]

    # Simulate restart and an inconclusive broker lookup.
    restored = BrokerExecutor(paper_trading=True)
    assert restored.state["order_submission_unresolved"]["AAPL"]["client_order_id"] == client_order_id
    monkeypatch.setattr(
        restored.trading_client,
        "get_order_by_client_id",
        lambda client_id: (_ for _ in ()).throw(
            TimeoutError("order lookup temporarily unavailable")
        ),
    )
    second_submit_attempts = []
    monkeypatch.setattr(
        restored.trading_client,
        "submit_order",
        lambda request: second_submit_attempts.append(request),
    )

    with pytest.raises(RuntimeError, match="refusing further orders for: AAPL"):
        restored.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert second_submit_attempts == []
    assert restored.state["order_submission_unresolved"]["AAPL"]["client_order_id"] == client_order_id



def test_accepted_submission_state_write_failure_persists_unresolved_intent_across_restart(
    alpaca_env, monkeypatch
):
    """An accepted broker order must not be resent if local acknowledgement persistence fails."""
    executor = BrokerExecutor(paper_trading=True)
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_snapshot_at": "2026-10-29T12:00:00+00:00",
        "account_data_source": "alpaca_account",
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})

    submitted = []
    accepted_order = {}

    def accepted_submit(request):
        submitted.append(request)
        accepted_order.update({
            "id": "broker-order-accepted-1",
            "client_order_id": request.client_order_id,
            "status": "new",
            "symbol": request.symbol,
            "side": request.side,
            "qty": str(request.qty),
            "filled_qty": "0",
            "type": request.type,
            "limit_price": getattr(request, "limit_price", None),
        })
        return type("BrokerOrder", (), accepted_order)()

    monkeypatch.setattr(executor.trading_client, "submit_order", accepted_submit)
    original_save_state = executor._save_state
    fail_once = {"pending": True}

    def fail_acknowledgement_persistence_once():
        if executor.state.get("order_submission_confirmed") and fail_once["pending"]:
            fail_once["pending"] = False
            raise OSError("simulated local state write failure after broker acceptance")
        return original_save_state()

    monkeypatch.setattr(executor, "_save_state", fail_acknowledgement_persistence_once)

    result = executor.execute_weights(
        PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
    )

    assert len(submitted) == 1
    assert result["orders"][0]["status"] == "unresolved"
    persisted = executor.state_file.read_text(encoding="utf-8")
    assert "submission_outcome_unconfirmed" in persisted
    client_order_id = executor.state["order_submission_unresolved"]["AAPL"]["client_order_id"]

    # After restart, broker lookup confirms the original order; execution must
    # remain blocked while that order is still active, with no second submission.
    restored = BrokerExecutor(paper_trading=True)
    assert restored.state["order_submission_unresolved"]["AAPL"]["client_order_id"] == client_order_id
    broker_order = type("BrokerOrder", (), accepted_order)()
    monkeypatch.setattr(restored.trading_client, "get_order_by_client_id", lambda client_id: broker_order)
    monkeypatch.setattr(restored.trading_client, "get_order_by_id", lambda order_id: broker_order)
    second_submit_attempts = []
    monkeypatch.setattr(
        restored.trading_client,
        "submit_order",
        lambda request: second_submit_attempts.append(request),
    )

    with pytest.raises(RuntimeError, match="refusing further orders for: AAPL"):
        restored.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert second_submit_attempts == []
    assert restored.state["order_submission_confirmed"][client_order_id]["order_id"] == "broker-order-accepted-1"
    assert "AAPL" not in restored.state.get("order_submission_unresolved", {})


def test_failed_pre_submission_state_write_never_sends_rebalance_order(
    alpaca_env, monkeypatch
):
    """A normal rebalance must not submit unless its unresolved intent is durable."""
    import json

    executor = BrokerExecutor(paper_trading=True)
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
        "account_snapshot_at": "2026-10-29T12:00:00+00:00",
        "account_data_source": "alpaca_account",
    })
    monkeypatch.setattr(executor, "get_positions", lambda: {})
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    monkeypatch.setattr(executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0})

    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )
    original_save_state = executor._save_state

    def fail_before_submission():
        if "AAPL" in executor.state.get("order_submission_unresolved", {}):
            raise OSError("simulated state write failure before broker submission")
        return original_save_state()

    monkeypatch.setattr(executor, "_save_state", fail_before_submission)

    with pytest.raises(OSError, match="before broker submission"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []
    persisted = json.loads(executor.state_file.read_text(encoding="utf-8"))
    assert "AAPL" not in persisted.get("order_submission_unresolved", {})
    assert persisted.get("order_submission_confirmed", {}) == {}



def test_unpriced_existing_position_blocks_new_orders_even_with_fresh_target_quote(
    alpaca_env, monkeypatch
):
    """A fresh target quote cannot compensate for unmeasurable existing exposure."""
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "get_account_status", lambda: {
        "cash": 8000.0,
        "portfolio_value": 10000.0,
        "buying_power": 8000.0,
        "equity": 10000.0,
        "account_data_fresh": True,
    })
    monkeypatch.setattr(
        executor,
        "get_positions",
        lambda: {"MSFT": {"market_value": 2000.0, "qty": 20.0}},
    )
    monkeypatch.setattr(executor, "_get_open_orders", lambda: [])
    # The quote adapter omits MSFT because its quote is stale or unavailable,
    # while AAPL has a valid quote for the proposed new position.
    monkeypatch.setattr(
        executor, "_get_prices_from_bars", lambda tickers: {"AAPL": 100.0}
    )
    submitted = []

    def submit_order(request):
        submitted.append(request)
        return SimpleNamespace(id="unexpected", status="accepted")

    monkeypatch.setattr(executor.trading_client, "submit_order", submit_order)

    with pytest.raises(
        RuntimeError,
        match="missing or invalid recent price for held position MSFT",
    ):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []
    assert executor.state.get("order_submission_unresolved", {}) == {}


@pytest.mark.parametrize(
    "field, value",
    [
        ("client_order_id", "different-client-id"),
        ("symbol", "MSFT"),
        ("side", "sell"),
        ("qty", "11"),
    ],
)
def test_unresolved_submission_keeps_intent_when_broker_order_identity_mismatches(
    alpaca_env, monkeypatch, field, value
):
    """An order lookup cannot resolve durable intent with a mismatched identity."""
    from types import SimpleNamespace

    executor = BrokerExecutor(paper_trading=True)
    intent = {
        "client_order_id": "client-123",
        "side": "buy",
        "quantity": 10.0,
        "price": 100.0,
        "pre_order_position_qty": 0.0,
        "created_at": "2026-10-29T12:00:00+00:00",
        "reason": "submission_outcome_unconfirmed",
    }
    executor.state["order_submission_unresolved"] = {"AAPL": intent}
    broker_order = {
        "id": "broker-order-123",
        "client_order_id": "client-123",
        "symbol": "AAPL",
        "side": "buy",
        "qty": "10",
        "status": "new",
        "filled_qty": "0",
    }
    broker_order[field] = value
    monkeypatch.setattr(
        executor.trading_client,
        "get_order_by_client_id",
        lambda client_id: SimpleNamespace(**broker_order),
    )

    executor._reconcile_unresolved_submissions()

    assert executor.state["order_submission_unresolved"]["AAPL"] == intent
    assert executor.state.get("order_submission_confirmed", {}) == {}

@pytest.mark.parametrize(
    "field",
    ["cash", "portfolio_value", "buying_power", "equity"],
)
@pytest.mark.parametrize("invalid_value", [True, False])
def test_account_status_rejects_boolean_financial_values(
    alpaca_env, monkeypatch, tmp_path, field, invalid_value
):
    """Boolean values must never be accepted as verified broker money values."""
    from types import SimpleNamespace

    monkeypatch.setenv(
        "STMAA_BROKER_STATE_FILE",
        str(tmp_path / "broker_state.json"),
    )
    executor = BrokerExecutor(paper_trading=True)
    account_values = {
        "id": "account-boolean-test",
        "status": "ACTIVE",
        "trading_blocked": False,
        "cash": 10000.0,
        "portfolio_value": 10000.0,
        "buying_power": 10000.0,
        "equity": 10000.0,
        "daytrade_count": 0,
    }
    account_values[field] = invalid_value
    monkeypatch.setattr(
        executor.trading_client,
        "get_account",
        lambda: SimpleNamespace(**account_values),
    )

    snapshot = executor.get_account_status()

    assert snapshot["account_data_fresh"] is False
    assert snapshot["cash"] is None
    assert snapshot["portfolio_value"] is None
    assert snapshot["buying_power"] is None
    assert snapshot["equity"] is None
    assert executor.state["account_data_fresh"] is False
    persisted = json.loads(executor.state_file.read_text(encoding="utf-8"))
    assert persisted["account_data_fresh"] is False


def _attempt_execution_lock_in_child_process(state_file, result_queue, ready_queue):
    """Acquire the same OS lock from an independent process."""
    import threading
    from pathlib import Path

    executor = BrokerExecutor.__new__(BrokerExecutor)
    executor.state_file = Path(state_file)
    executor.execution_lock_timeout_seconds = 0.15
    executor._execution_lock_local = threading.local()
    # Signal only after the spawned interpreter has imported the test module and
    # completed child setup. Process startup time must not be measured as lock
    # acquisition time (notably on macOS Intel runners).
    ready_queue.put("ready")
    try:
        with executor.execution_lock():
            result_queue.put("acquired")
    except RuntimeError as exc:
        result_queue.put(str(exc))


def test_execution_lock_serializes_independent_processes(alpaca_env, tmp_path):
    """A second process must fail closed while another process owns the execution lock."""
    import multiprocessing

    executor = BrokerExecutor()
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    ready_queue = context.Queue()

    with executor.execution_lock():
        child = context.Process(
            target=_attempt_execution_lock_in_child_process,
            args=(str(executor.state_file), result_queue, ready_queue),
        )
        child.start()
        try:
            # Wait for child initialization separately; the lock timeout is
            # asserted only after the child is ready to attempt flock().
            assert ready_queue.get(timeout=30) == "ready"
            child.join(timeout=3)
            assert not child.is_alive(), "child process did not respect execution-lock timeout"
            assert child.exitcode == 0
            result = result_queue.get(timeout=1)
        finally:
            if child.is_alive():
                child.terminate()
                child.join(timeout=5)

    assert result == "Timed out acquiring broker execution lock; refusing execution"


def test_stale_executor_cannot_overwrite_newer_persisted_state(alpaca_env):
    """An executor initialized from an old revision must not overwrite a newer writer."""
    first = BrokerExecutor()
    second = BrokerExecutor()

    initial_revision = first.state["state_revision"]
    assert second.state["state_revision"] == initial_revision

    first.state["total_orders"] = 11
    first._save_state()

    second.state["total_orders"] = 22
    with pytest.raises(
        RuntimeError,
        match="Persisted broker state changed in another process; refusing stale overwrite",
    ):
        second._save_state()

    persisted = json.loads(first.state_file.read_text(encoding="utf-8"))
    assert persisted["total_orders"] == 11
    assert persisted["state_revision"] == initial_revision + 1



def test_emergency_liquidation_refreshes_positions_and_open_orders_before_each_close(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def __init__(self):
            self.positions = [
                SimpleNamespace(symbol="AAPL", qty="3"),
                SimpleNamespace(symbol="TSLA", qty="-2"),
            ]
            self.closed = []
            self.cancelled = []

        def get_all_positions(self):
            return [
                SimpleNamespace(symbol=position.symbol, qty=position.qty)
                for position in self.positions
            ]

        def cancel_order_by_id(self, order_id):
            self.cancelled.append(order_id)

        def close_position(self, symbol):
            self.closed.append(symbol)
            if symbol == "AAPL":
                self.positions = [
                    SimpleNamespace(symbol="AAPL", qty="0"),
                    SimpleNamespace(symbol="TSLA", qty="-1"),
                    SimpleNamespace(symbol="MSFT", qty="4"),
                ]
            elif symbol == "TSLA":
                self.positions = [
                    SimpleNamespace(symbol="AAPL", qty="0"),
                    SimpleNamespace(symbol="TSLA", qty="0"),
                    SimpleNamespace(symbol="MSFT", qty="4"),
                ]
            elif symbol == "MSFT":
                self.positions = [
                    SimpleNamespace(symbol="AAPL", qty="0"),
                    SimpleNamespace(symbol="TSLA", qty="0"),
                    SimpleNamespace(symbol="MSFT", qty="0"),
                ]
            return SimpleNamespace(id=f"close-{symbol}", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    appearing_order = SimpleNamespace(id="manual-open-1", symbol="NVDA")
    aapl_close = SimpleNamespace(id="close-AAPL", symbol="AAPL")
    tsla_close = SimpleNamespace(id="close-TSLA", symbol="TSLA")
    snapshots = iter([
        [], [], [],  # initial pass and AAPL pre/post checks
        [aapl_close, appearing_order], [aapl_close],
        [aapl_close, tsla_close], [aapl_close, tsla_close],
    ])
    monkeypatch.setattr(
        executor, "_get_open_orders", lambda: next(snapshots, [])
    )

    liquidations = executor._liquidate_all_positions([])

    assert fake.closed == ["AAPL", "TSLA", "MSFT"]
    assert fake.cancelled == ["manual-open-1"]
    assert [item["quantity"] for item in liquidations] == [3.0, 1.0, 4.0]
    assert [item["ticker"] for item in liquidations] == ["AAPL", "TSLA", "MSFT"]


def test_emergency_liquidation_stops_if_new_open_order_cannot_be_cancelled(
    alpaca_env, monkeypatch
):
    from types import SimpleNamespace

    executor = BrokerExecutor()
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def __init__(self):
            self.positions = [
                SimpleNamespace(symbol="AAPL", qty="1"),
                SimpleNamespace(symbol="TSLA", qty="2"),
            ]
            self.closed = []
            self.cancelled = []

        def get_all_positions(self):
            return list(self.positions)

        def cancel_order_by_id(self, order_id):
            self.cancelled.append(order_id)

        def close_position(self, symbol):
            self.closed.append(symbol)
            return SimpleNamespace(id=f"close-{symbol}", status="accepted")

    fake = FakeTradingClient()
    executor.trading_client = fake
    appearing_order = SimpleNamespace(id="manual-open-2", symbol="NVDA")
    snapshots = iter([
        [], [], [],                  # initial pass and AAPL pre/post checks
        [appearing_order], [appearing_order],  # cancellation has not completed
    ])
    monkeypatch.setattr(
        executor, "_get_open_orders", lambda: next(snapshots, [])
    )

    with pytest.raises(
        RuntimeError,
        match="broker confirms unrelated open orders are cancelled",
    ):
        executor._liquidate_all_positions([])

    assert fake.closed == ["AAPL"]
    assert fake.cancelled == ["manual-open-2"]


def test_accepted_emergency_close_survives_post_accept_persistence_failure_and_restart(
    alpaca_env, monkeypatch
):
    """A broker-accepted close must be recovered from the durable intent after a failed state commit."""
    from datetime import datetime
    from types import SimpleNamespace
    import json
    import src.execution.broker_executor as broker_executor_module

    first = BrokerExecutor()
    original_replace = broker_executor_module.os.replace
    replace_calls = {"count": 0}

    def fail_second_replace(source, destination):
        replace_calls["count"] += 1
        if replace_calls["count"] == 2:
            raise OSError("simulated state commit failure after broker acceptance")
        return original_replace(source, destination)

    monkeypatch.setattr(broker_executor_module.os, "replace", fail_second_replace)

    class FirstBroker:
        def __init__(self):
            self.close_calls = []

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(id="accepted-close-after-write-failure", status="accepted")

    first_broker = FirstBroker()
    first.trading_client = first_broker
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])

    with pytest.raises(
        OSError,
        match="simulated state commit failure after broker acceptance",
    ):
        first._liquidate_all_positions([])

    assert first_broker.close_calls == ["AAPL"]
    persisted_after_failure = json.loads(
        first.state_file.read_text(encoding="utf-8")
    )
    intent = persisted_after_failure["emergency_liquidation_unresolved"]["AAPL"]
    assert intent["requested_qty"] == 1.0
    assert intent["expected_side"] == "sell"
    assert persisted_after_failure["emergency_liquidation_pending"] == {}

    # A fresh process sees the durable pre-submit intent and reconciles the
    # accepted broker order from history instead of submitting a duplicate.
    resumed = BrokerExecutor()
    broker_created_at = datetime.fromisoformat(intent["created_at"])

    class ResumedBroker:
        def __init__(self):
            self.close_calls = []
            self.history_reads = 0

        def get_all_positions(self):
            return [SimpleNamespace(symbol="AAPL", qty="1")]

        def get_orders(self, **kwargs):
            self.history_reads += 1
            return [
                SimpleNamespace(
                    id="accepted-close-after-write-failure",
                    symbol="AAPL",
                    side="sell",
                    qty="1",
                    created_at=broker_created_at,
                    status="accepted",
                    replaced_by=None,
                )
            ]

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            raise AssertionError("restart must not submit a duplicate emergency close")

    resumed_broker = ResumedBroker()
    resumed.trading_client = resumed_broker
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])

    assert resumed._liquidate_all_positions([]) == []
    assert resumed_broker.history_reads == 1
    assert resumed_broker.close_calls == []
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "accepted-close-after-write-failure"
    }
    assert resumed.state["emergency_liquidation_unresolved"] == {}

    persisted_after_recovery = json.loads(
        resumed.state_file.read_text(encoding="utf-8")
    )
    assert persisted_after_recovery["emergency_liquidation_pending"] == {
        "AAPL": "accepted-close-after-write-failure"
    }
    assert persisted_after_recovery["emergency_liquidation_unresolved"] == {}

def test_emergency_liquidation_resumes_remaining_symbols_after_mid_sequence_restart(
    alpaca_env, monkeypatch
):
    """Restart must preserve an accepted close and continue with untouched symbols."""
    from types import SimpleNamespace

    first = BrokerExecutor()

    class InterruptedBroker:
        def __init__(self):
            self.position_reads = 0
            self.close_calls = []

        def get_all_positions(self):
            self.position_reads += 1
            if self.position_reads == 1:
                return [
                    SimpleNamespace(symbol="AAPL", qty="1"),
                    SimpleNamespace(symbol="TSLA", qty="2"),
                ]
            raise RuntimeError("simulated process interruption after first accepted close")

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(id=f"close-{symbol}", status="accepted")

    first_broker = InterruptedBroker()
    first.trading_client = first_broker
    monkeypatch.setattr(first, "_get_open_orders", lambda: [])

    with pytest.raises(
        RuntimeError,
        match="simulated process interruption after first accepted close",
    ):
        first._liquidate_all_positions([])

    assert first_broker.close_calls == ["AAPL"]
    persisted = json.loads(first.state_file.read_text(encoding="utf-8"))
    assert persisted["emergency_liquidation_pending"] == {"AAPL": "close-AAPL"}
    assert persisted["emergency_liquidation_unresolved"] == {}

    # A fresh executor must recognize the first close as still active, avoid
    # resubmitting it, and continue with TSLA, which was never submitted.
    resumed = BrokerExecutor()

    class ResumedBroker:
        def __init__(self):
            self.close_calls = []
            self.position_reads = 0
            self.order_lookups = []

        def get_all_positions(self):
            self.position_reads += 1
            return [
                SimpleNamespace(symbol="AAPL", qty="1"),
                SimpleNamespace(symbol="TSLA", qty="2"),
            ]

        def get_order_by_id(self, order_id):
            self.order_lookups.append(order_id)
            return SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                status="accepted",
            )

        def close_position(self, symbol):
            self.close_calls.append(symbol)
            return SimpleNamespace(id=f"close-{symbol}", status="accepted")

    resumed_broker = ResumedBroker()
    resumed.trading_client = resumed_broker
    monkeypatch.setattr(resumed, "_get_open_orders", lambda: [])

    liquidations = resumed._liquidate_all_positions([])

    assert resumed_broker.order_lookups == ["close-AAPL"]
    assert resumed_broker.close_calls == ["TSLA"]
    assert [item["ticker"] for item in liquidations] == ["TSLA"]
    assert resumed.state["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL",
        "TSLA": "close-TSLA",
    }
    assert resumed.state["emergency_liquidation_unresolved"] == {}

    persisted_after_resume = json.loads(
        resumed.state_file.read_text(encoding="utf-8")
    )
    assert persisted_after_resume["emergency_liquidation_pending"] == {
        "AAPL": "close-AAPL",
        "TSLA": "close-TSLA",
    }
    assert persisted_after_resume["emergency_liquidation_unresolved"] == {}


@pytest.mark.parametrize(
    "history, expected_order_id",
    [
        (
            [
                ("close-a", "close-b", None, "replaced", 1),
                ("close-b", "close-c", "close-a", "replaced", 2),
                ("close-c", None, "close-b", "accepted", 3),
            ],
            "close-c",
        ),
        (
            [
                # An unrelated replacement chain with a different side/size
                # must not suppress the independent matching close order.
                ("unrelated-a", "unrelated-b", None, "replaced", 1, "buy", "9"),
                ("unrelated-b", None, "unrelated-a", "accepted", 2, "buy", "9"),
                ("independent-close", None, None, "accepted", 3, "sell", "1"),
            ],
            "independent-close",
        ),
    ],
)
def test_unresolved_liquidation_validates_complete_replacement_ancestry(
    alpaca_env, monkeypatch, history, expected_order_id
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    orders = []
    for entry in history:
        order_id, replaced_by, replaces, status, offset, *rest = entry
        side, qty = rest if rest else ("sell", "1")
        orders.append(
            SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                side=side,
                qty=qty,
                status=status,
                replaced_by=replaced_by,
                replaces=replaces,
                created_at=created_at + timedelta(seconds=offset),
            )
        )

    class FakeTradingClient:
        def get_orders(self, filter):
            return orders

    executor.trading_client = FakeTradingClient()
    active_pending = {}

    unresolved = executor._reconcile_unresolved_liquidation_intents({}, active_pending)

    assert unresolved == {}
    assert active_pending == {"AAPL": expected_order_id}


@pytest.mark.parametrize(
    "history",
    [
        # The child points to a parent absent from the queried history.
        [("child", None, "missing-parent", "accepted", 1)],
        # The parent points to a child absent from the queried history.
        [("parent", "missing-child", None, "replaced", 1)],
        # Two parents claim the same child.
        [
            ("parent-a", "child", None, "replaced", 1),
            ("parent-b", "child", None, "replaced", 2),
            ("child", None, "parent-a", "accepted", 3),
        ],
        # Parent and child disagree about the replacement relationship.
        [
            ("parent", "child", None, "replaced", 1),
            ("child", None, "different-parent", "accepted", 2),
        ],
        # A cycle in the replacement ancestry must never be accepted.
        [
            ("parent-a", "child", "child", "replaced", 1),
            ("child", "parent-a", "parent-a", "replaced", 2),
        ],
    ],
)
def test_unresolved_liquidation_keeps_incomplete_or_conflicting_replacement_chain_unresolved(
    alpaca_env, monkeypatch, history
):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    intent = {
        "created_at": created_at.isoformat(),
        "requested_qty": 1.0,
        "expected_side": "sell",
        "reason": "close_submission_outcome_unconfirmed",
    }
    executor.state["emergency_liquidation_unresolved"] = {"AAPL": intent}
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    orders = []
    for order_id, replaced_by, replaces, status, offset in history:
        orders.append(
            SimpleNamespace(
                id=order_id,
                symbol="AAPL",
                side="sell",
                qty="1",
                status=status,
                replaced_by=replaced_by,
                replaces=replaces,
                created_at=created_at + timedelta(seconds=offset),
            )
        )

    class FakeTradingClient:
        def get_orders(self, filter):
            return orders

    executor.trading_client = FakeTradingClient()
    active_pending = {}

    unresolved = executor._reconcile_unresolved_liquidation_intents({}, active_pending)

    assert unresolved == {"AAPL": intent}
    assert active_pending == {}


@pytest.mark.parametrize(
    "order_created_at, expected_match",
    [
        # Both endpoints of the documented reconciliation window are inclusive.
        ("lower-bound", True),
        ("upper-bound", True),
        ("before-window", False),
        ("after-window", False),
        ("equivalent-offset", True),
        ("naive", False),
        ("malformed", False),
    ],
)
def test_unresolved_liquidation_requires_aware_timestamp_inside_exact_window(
    alpaca_env, monkeypatch, order_created_at, expected_match
):
    """Only timezone-aware broker timestamps inside the inclusive window can resolve an intent."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    executor = BrokerExecutor()
    created_at = datetime(2026, 10, 30, 12, 0, 0, tzinfo=timezone.utc)
    candidates = {
        "lower-bound": created_at - timedelta(seconds=5),
        "upper-bound": created_at + timedelta(minutes=5),
        "before-window": created_at - timedelta(seconds=5, microseconds=1),
        "after-window": created_at + timedelta(minutes=5, microseconds=1),
        "equivalent-offset": (
            created_at + timedelta(seconds=1)
        ).astimezone(timezone(timedelta(hours=2))),
        "naive": (created_at + timedelta(seconds=1)).replace(tzinfo=None),
        "malformed": "not-a-broker-timestamp",
    }
    executor.state["emergency_liquidation_unresolved"] = {
        "AAPL": {
            "created_at": created_at.isoformat(),
            "requested_qty": 1.0,
            "expected_side": "sell",
            "reason": "close_submission_outcome_unconfirmed",
        }
    }
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    order = SimpleNamespace(
        id="timestamp-candidate",
        symbol="AAPL",
        side="sell",
        qty="1",
        status="accepted",
        replaced_by=None,
        replaces=None,
        created_at=candidates[order_created_at],
    )

    class FakeTradingClient:
        def get_orders(self, filter):
            return [order]

    executor.trading_client = FakeTradingClient()
    active_pending = {}
    unresolved = executor._reconcile_unresolved_liquidation_intents({}, active_pending)

    if expected_match:
        assert unresolved == {}
        assert active_pending == {"AAPL": "timestamp-candidate"}
    else:
        assert unresolved["AAPL"]["created_at"] == created_at.isoformat()
        assert active_pending == {}


@pytest.mark.parametrize(
    "intent_created_at",
    [
        "2026-10-30T12:00:00",  # Naive local/UTC interpretation is ambiguous.
        "not-a-valid-intent-timestamp",
    ],
)
def test_unresolved_liquidation_keeps_intent_with_naive_or_malformed_intent_timestamp(
    alpaca_env, monkeypatch, intent_created_at
):
    """An ambiguous persisted intent timestamp must never trigger broker-history matching."""
    executor = BrokerExecutor()
    intent = {
        "created_at": intent_created_at,
        "requested_qty": 1.0,
        "expected_side": "sell",
        "reason": "close_submission_outcome_unconfirmed",
    }
    executor.state["emergency_liquidation_unresolved"] = {"AAPL": intent}
    monkeypatch.setattr(executor, "_save_state", lambda: None)

    class FakeTradingClient:
        def __init__(self):
            self.history_reads = 0

        def get_orders(self, filter):
            self.history_reads += 1
            return []

    fake = FakeTradingClient()
    executor.trading_client = fake
    active_pending = {}

    unresolved = executor._reconcile_unresolved_liquidation_intents({}, active_pending)

    assert unresolved == {"AAPL": intent}
    assert active_pending == {}
    assert fake.history_reads == 0


@pytest.mark.parametrize(
    ("age_seconds", "spread_pct", "expected"),
    [
        (299, 1.9, {"AAPL": 100.0}),
        (301, 1.9, {}),
        (10, 2.01, {}),
        (10, None, {}),
    ],
)
def test_execution_quote_contract_rejects_stale_wide_or_unknown_spread(
    alpaca_env, monkeypatch, age_seconds, spread_pct, expected
):
    executor = BrokerExecutor()
    timestamp = (datetime.now(timezone.utc) - timedelta(seconds=age_seconds)).isoformat()
    quote = {"price": 100.0, "timestamp": timestamp}
    if spread_pct is not None:
        quote["spread_pct"] = spread_pct
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {"AAPL": quote},
    )

    assert executor._get_prices_from_bars(["AAPL"]) == expected


def test_execute_weights_blocks_anomalous_spread_without_submission(
    alpaca_env, monkeypatch
):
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
    timestamp = datetime.now(timezone.utc).isoformat()
    monkeypatch.setattr(
        executor.alpaca_feed,
        "get_latest_quotes",
        lambda tickers, feed=None: {
            ticker: {"price": 100.0, "timestamp": timestamp, "spread_pct": 2.5}
            for ticker in tickers
        },
    )
    submitted = []
    monkeypatch.setattr(
        executor.trading_client,
        "submit_order",
        lambda request: submitted.append(request),
    )

    with pytest.raises(RuntimeError, match="valid prices unavailable for: AAPL"):
        executor.execute_weights(
            PortfolioWeights(weights=np.array([0.1]), tickers=["AAPL"])
        )

    assert submitted == []



def test_execution_quotes_request_iex_for_full_configured_symbol_universe(
    alpaca_env, monkeypatch
):
    symbols = ("AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META")
    executor = BrokerExecutor(configured_symbols=list(symbols))
    timestamp = datetime.now(timezone.utc).isoformat()
    requested = {}
    quotes = {
        symbol: {
            "price": float(index + 100),
            "timestamp": timestamp,
            "spread_pct": 0.1,
        }
        for index, symbol in enumerate(symbols)
    }

    def get_latest_quotes(tickers, feed=None):
        requested["tickers"] = tuple(tickers)
        requested["feed"] = feed
        return quotes

    monkeypatch.setattr(executor.alpaca_feed, "get_latest_quotes", get_latest_quotes)

    prices = executor._get_prices_from_bars(list(symbols))

    assert requested == {"tickers": symbols, "feed": "iex"}
    assert prices == {symbol: float(index + 100) for index, symbol in enumerate(symbols)}


def _make_submission_api_error(status_code):
    response = SimpleNamespace(
        response=SimpleNamespace(status_code=status_code)
    )
    return APIError(
        json.dumps({"code": "test_error", "message": f"HTTP {status_code}"}),
        http_error=response,
    )


def _seed_422_unresolved_intent(executor):
    intent = {
        "client_order_id": "stmaa-422-client-1",
        "side": "buy",
        "quantity": 10.0,
        "price": 100.0,
        "pre_order_position_qty": 0.0,
        "created_at": "2026-10-29T12:00:00+00:00",
        "reason": "submission_outcome_unconfirmed",
        "order_type": "market",
        "limit_price": None,
    }
    executor.state["order_submission_unresolved"]["AAPL"] = intent
    executor._save_state()
    return intent


def test_422_lookup_404_archives_rejection_and_clears_only_matching_intent(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(paper_trading=True)
    intent = _seed_422_unresolved_intent(executor)
    rejection = _make_submission_api_error(422)

    def not_found(client_order_id):
        assert client_order_id == intent["client_order_id"]
        raise _make_submission_api_error(404)

    monkeypatch.setattr(
        executor.trading_client, "get_order_by_client_id", not_found
    )

    resolution, order_info = executor._resolve_submission_after_422(
        "AAPL", intent, rejection
    )

    assert resolution == "rejected"
    assert order_info is None
    assert "AAPL" not in executor.state["order_submission_unresolved"]
    archived = executor.state["order_submission_rejected"][
        intent["client_order_id"]
    ]
    assert archived["http_status"] == 422
    assert archived["status"] == "rejected"
    assert archived["ticker"] == "AAPL"
    persisted = json.loads(executor.state_file.read_text(encoding="utf-8"))
    assert intent["client_order_id"] in persisted["order_submission_rejected"]


def test_422_lookup_matching_order_confirms_original_submission(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(paper_trading=True)
    intent = _seed_422_unresolved_intent(executor)
    rejection = _make_submission_api_error(422)
    broker_order = SimpleNamespace(
        id="broker-order-after-422",
        client_order_id=intent["client_order_id"],
        symbol="AAPL",
        side="buy",
        qty="10",
        status="new",
        filled_qty="0",
        type="market",
        limit_price=None,
    )
    monkeypatch.setattr(
        executor.trading_client,
        "get_order_by_client_id",
        lambda client_order_id: broker_order,
    )

    resolution, order_info = executor._resolve_submission_after_422(
        "AAPL", intent, rejection
    )

    assert resolution == "confirmed"
    assert order_info["order_id"] == "broker-order-after-422"
    assert "AAPL" not in executor.state["order_submission_unresolved"]
    assert intent["client_order_id"] in executor.state["order_submission_confirmed"]


@pytest.mark.parametrize("lookup_result", ["http_503", "timeout", "none", "mismatch"])
def test_422_inconclusive_or_mismatched_lookup_retains_unresolved_intent(
    alpaca_env, monkeypatch, lookup_result
):
    executor = BrokerExecutor(paper_trading=True)
    intent = _seed_422_unresolved_intent(executor)
    rejection = _make_submission_api_error(422)

    def lookup(client_order_id):
        if lookup_result == "http_503":
            raise _make_submission_api_error(503)
        if lookup_result == "timeout":
            raise TimeoutError("lookup timed out")
        if lookup_result == "none":
            return None
        return SimpleNamespace(
            id="broker-order-mismatch",
            client_order_id=client_order_id,
            symbol="MSFT",
            side="buy",
            qty="10",
            status="new",
            filled_qty="0",
            type="market",
            limit_price=None,
        )

    monkeypatch.setattr(
        executor.trading_client, "get_order_by_client_id", lookup
    )

    resolution, order_info = executor._resolve_submission_after_422(
        "AAPL", intent, rejection
    )

    assert resolution == "unresolved"
    assert order_info is None
    assert executor.state["order_submission_unresolved"]["AAPL"] == intent
    assert executor.state["order_submission_rejected"] == {}
    assert executor.state["order_submission_confirmed"] == {}


def test_422_rejection_persistence_failure_rolls_back_unresolved_state(
    alpaca_env, monkeypatch
):
    executor = BrokerExecutor(paper_trading=True)
    intent = _seed_422_unresolved_intent(executor)
    rejection = _make_submission_api_error(422)

    def not_found(client_order_id):
        raise _make_submission_api_error(404)

    monkeypatch.setattr(
        executor.trading_client, "get_order_by_client_id", not_found
    )
    monkeypatch.setattr(
        executor, "_save_state",
        lambda: (_ for _ in ()).throw(OSError("simulated disk failure")),
    )

    with pytest.raises(OSError, match="simulated disk failure"):
        executor._resolve_submission_after_422("AAPL", intent, rejection)

    assert executor.state["order_submission_unresolved"]["AAPL"] == intent
    assert executor.state["order_submission_rejected"] == {}
