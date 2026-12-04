import argparse
import logging
from datetime import datetime, timezone
from contextlib import nullcontext

import pytest

import scripts.stmaa_paper_single_buy as single_buy_cli
from src.execution.broker_executor import (
    BrokerExecutor,
    _resolve_execution_target_notional,
    _single_order_execution_tickers,
    _single_order_target_notional,
    _validate_single_order_buy_delta,
)
from scripts.stmaa_paper_single_buy import _parse_notional


def test_single_order_buy_adds_only_requested_notional():
    assert _single_order_target_notional(125.50, 10.00) == pytest.approx(135.50)


@pytest.mark.parametrize("current, requested", [(-1, 10), (100, 0), (100, -1), (float("nan"), 10)])
def test_single_order_buy_rejects_invalid_exposure_or_notional(current, requested):
    with pytest.raises((RuntimeError, ValueError)):
        _single_order_target_notional(current, requested)


def test_single_order_execution_targets_only_requested_symbol():
    assert _single_order_execution_tickers(
        ["AAPL"], ["AAPL", "MSFT", "NVDA"], {"symbol": "AAPL"}
    ) == ["AAPL"]


def test_normal_rebalance_still_includes_existing_positions():
    assert _single_order_execution_tickers(
        ["AAPL"], ["MSFT", "AAPL"], None
    ) == ["AAPL", "MSFT"]


def test_single_order_target_notional_does_not_change_other_symbols():
    single_order = {"symbol": "AAPL", "side": "buy", "notional_usd": "10"}
    assert _resolve_execution_target_notional(
        "AAPL", 0.0, 100.0, 100_000.0, single_order
    ) == pytest.approx(110.0)
    assert _resolve_execution_target_notional(
        "MSFT", 0.15, 15_000.0, 100_000.0, single_order
    ) == pytest.approx(15_000.0)


def test_execute_single_buy_builds_one_symbol_request_without_broker_call():
    captured = {}

    class Executor:
        def _assert_paper_mutation_allowed(self):
            captured["paper_guard"] = True

        def execution_lock(self):
            return nullcontext()

        def _execute_weights_locked(self, weights, min_notional):
            captured["weights"] = weights
            captured["min_notional"] = min_notional
            return {"orders": []}

    result = BrokerExecutor.execute_single_buy(Executor(), " aapl ", 10.0, 1.0)

    assert result == {"orders": []}
    assert captured["paper_guard"] is True
    assert captured["weights"].tickers == ["AAPL"]
    assert captured["weights"].weights.tolist() == [0.0]
    assert captured["weights"].metadata["single_order"] == {
        "symbol": "AAPL",
        "side": "buy",
        "notional_usd": "10.0",
    }
    assert captured["min_notional"] == 1.0


def test_execute_single_buy_rejects_non_finite_notional():
    class Executor:
        def _assert_paper_mutation_allowed(self):
            pass

        def _execute_weights_locked(self, *_args, **_kwargs):
            raise AssertionError("execution must not start for an invalid notional")

    with pytest.raises(ValueError, match="no greater than"):
        BrokerExecutor.execute_single_buy(Executor(), "AAPL", float("inf"))


def test_p4_2_cli_notional_is_capped_at_ten_usd():
    from decimal import Decimal

    assert _parse_notional("10.00") == Decimal("10.00")
    with pytest.raises(argparse.ArgumentTypeError, match="no greater than"):
        _parse_notional("10.01")


def test_single_order_buy_delta_must_not_sell_or_exceed_request():
    _validate_single_order_buy_delta(9.5, 10.0)
    with pytest.raises(RuntimeError, match="reduce an existing position"):
        _validate_single_order_buy_delta(-1.0, 10.0)
    with pytest.raises(RuntimeError, match="exceed the request"):
        _validate_single_order_buy_delta(10.1, 10.0)


def test_p4_2_cli_rejects_nan_notional():
    with pytest.raises(argparse.ArgumentTypeError, match="no greater than"):
        _parse_notional("NaN")


def test_p4_2_cli_passes_validated_strategy_universe_to_executor(monkeypatch):
    captured = {}

    class FakeExecutor:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.trading_client = object()

        def _assert_paper_mutation_allowed(self):
            pass

    monkeypatch.setattr(single_buy_cli, "_paper_credentials", lambda: ("paper-key", "paper-secret"))
    monkeypatch.setattr(
        single_buy_cli,
        "load_effective_environment",
        lambda _root: {"STMAA_TICKERS": "AAPL,MSFT"},
    )
    monkeypatch.setattr(single_buy_cli, "BrokerExecutor", FakeExecutor)
    monkeypatch.setattr(single_buy_cli, "install_stop_signal_handlers", lambda _event: None)
    monkeypatch.setattr(
        single_buy_cli,
        "run_preflight",
        lambda *_args: {"overall": "PASS", "checks_passed": 5, "checks_total": 5},
    )

    assert single_buy_cli.main(["--symbol", "AAPL", "--notional-usd", "10.00"]) == 0
    assert captured["configured_symbols"] == ["AAPL", "MSFT"]


def test_p4_2_cli_reports_unresolved_submission_without_claiming_acknowledgement(monkeypatch, capsys):
    from types import SimpleNamespace

    class FakeExecutor:
        def __init__(self, **_kwargs):
            self.trading_client = object()

        def _assert_paper_mutation_allowed(self):
            pass

        def execute_single_buy(self, *_args):
            return {
                "orders": [{
                    "ticker": "AAPL",
                    "side": "buy",
                    "quantity": 0.028791,
                    "client_order_id": "unresolved-client-id",
                    "order_id": None,
                    "status": "unresolved",
                }]
            }

    monkeypatch.setattr(single_buy_cli, "_paper_credentials", lambda: ("paper-key", "paper-secret"))
    monkeypatch.setattr(single_buy_cli, "load_effective_environment", lambda _root: {})
    monkeypatch.setattr(
        single_buy_cli, "load_strategy_config", lambda _env: SimpleNamespace(tickers=["AAPL"])
    )
    monkeypatch.setattr(single_buy_cli, "BrokerExecutor", FakeExecutor)
    monkeypatch.setattr(single_buy_cli, "install_stop_signal_handlers", lambda _event: None)
    monkeypatch.setattr(
        single_buy_cli,
        "run_preflight",
        lambda *_args: {"overall": "PASS", "checks_passed": 5, "checks_total": 5},
    )

    result = single_buy_cli.main([
        "--symbol", "AAPL", "--notional-usd", "10.00", "--execute-paper-order"
    ])

    output = capsys.readouterr().out
    assert result == 2
    assert "SUBMISSION: unresolved; broker acknowledgement was not confirmed" in output
    assert "one Paper order acknowledged and persisted" not in output


def test_execution_price_marks_request_realtime_iex_quotes():
    captured = {}

    class Feed:
        def get_latest_quotes(self, tickers, feed=None):
            captured["tickers"] = tickers
            captured["feed"] = feed
            return {
                "AAPL": {
                    "price": 100.0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "spread_pct": 0.1,
                }
            }

    executor = object.__new__(BrokerExecutor)
    executor.alpaca_feed = Feed()
    executor.logger = logging.getLogger("test.execution_quote_feed")

    assert executor._get_prices_from_bars(["AAPL"]) == {"AAPL": 100.0}
    assert captured == {"tickers": ["AAPL"], "feed": "iex"}
