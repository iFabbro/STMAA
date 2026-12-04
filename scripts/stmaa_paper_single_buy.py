"""One-shot, bounded Alpaca Paper BUY through BrokerExecutor's DAY safety path.

Default mode is read-only preflight. Submission requires --execute-paper-order.
This command never starts the trading loop, retries, or cancels an order.
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.broker_executor import BrokerExecutor  # noqa: E402
from src.execution.paper_smoke_control import install_stop_signal_handlers  # noqa: E402
from src.utils.env_config import load_effective_environment  # noqa: E402
from src.utils.paper_preflight import run_preflight  # noqa: E402
from src.utils.startup_config import load_strategy_config  # noqa: E402

PAPER_ENDPOINT = "https://paper-api.alpaca.markets"
MAX_P4_2_NOTIONAL_USD = Decimal("10.00")
SUPPORTED_SYMBOLS = ("AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META")


def _paper_credentials() -> tuple[str, str]:
    configured = dotenv_values(ROOT / ".env")
    mode = os.environ.get("STMAA_TRADING_MODE", configured.get("STMAA_TRADING_MODE", "paper"))
    endpoint = os.environ.get("ALPACA_BASE_URL", configured.get("ALPACA_BASE_URL", PAPER_ENDPOINT))
    if mode != "paper" or str(endpoint).rstrip("/") != PAPER_ENDPOINT:
        raise RuntimeError("P4.2 command requires the exact Alpaca Paper mode and endpoint")
    key = os.environ.get("ALPACA_API_KEY") or configured.get("ALPACA_API_KEY") or ""
    secret = os.environ.get("ALPACA_API_SECRET") or configured.get("ALPACA_API_SECRET") or ""
    if not str(key).strip() or not str(secret).strip():
        raise RuntimeError("Alpaca Paper credentials are missing")
    return str(key), str(secret)


def _parse_notional(value: str) -> Decimal:
    try:
        notional = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("notional must be a decimal USD amount") from exc
    if (
        not notional.is_finite()
        or notional <= 0
        or notional > MAX_P4_2_NOTIONAL_USD
    ):
        raise argparse.ArgumentTypeError(
            f"notional must be positive and no greater than {MAX_P4_2_NOTIONAL_USD} USD"
        )
    return notional


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="STMAA one-shot Paper BUY; read-only preflight unless explicitly enabled"
    )
    parser.add_argument("--symbol", required=True, choices=SUPPORTED_SYMBOLS)
    parser.add_argument("--notional-usd", required=True, type=_parse_notional)
    parser.add_argument(
        "--execute-paper-order",
        action="store_true",
        help=(
            "submit the single Paper BUY after preflight; "
            "requires separate operator authorization"
        ),
    )
    args = parser.parse_args(argv)

    # Resolve the same validated strategy universe used by normal STMAA
    # startup, including .env values and process-environment overrides.
    strategy = load_strategy_config(load_effective_environment(ROOT))
    key, secret = _paper_credentials()
    stop_event = threading.Event()
    install_stop_signal_handlers(stop_event)
    executor = BrokerExecutor(
        api_key=key,
        api_secret=secret,
        base_url=PAPER_ENDPOINT,
        paper_trading=True,
        configured_symbols=list(strategy.tickers),
        stop_event=stop_event,
    )
    executor._assert_paper_mutation_allowed()

    preflight = run_preflight(ROOT, executor.trading_client)
    print(
        f"PREFLIGHT: {preflight.get('overall')} "
        f"({preflight.get('checks_passed')}/{preflight.get('checks_total')})"
    )
    if preflight.get("overall") != "PASS":
        raise SystemExit("BLOCKED: read-only Paper preflight did not pass")

    print(f"PLAN: symbol={args.symbol} side=buy order_type=limit time_in_force=day")
    print(f"PLAN: maximum_notional_usd={args.notional_usd}")
    print("PLAN: one symbol only; no loop, retry, cancellation, or position close")
    if not args.execute_paper_order:
        print("MODE: dry-run; no broker mutation requested")
        return 0

    result = executor.execute_single_buy(args.symbol, float(args.notional_usd))
    orders = result.get("orders", [])
    if len(orders) != 1:
        print(f"SUBMISSION: no single order confirmed (orders={len(orders)})")
        return 2

    order = orders[0]
    print(f"ORDER: symbol={order.get('ticker')} side={order.get('side')}")
    print(f"ORDER: quantity={order.get('quantity')}")
    print(f"ORDER: client_order_id={order.get('client_order_id')}")
    print(f"ORDER: broker_order_id_present={bool(order.get('order_id'))}")
    print(f"ORDER: initial_status={order.get('status', 'unknown')}")
    if order.get("status") == "unresolved" or not order.get("order_id"):
        print("SUBMISSION: unresolved; broker acknowledgement was not confirmed")
        print("NEXT: use the existing read-only reconciliation path; do not retry or cancel")
        return 2
    print("SUBMISSION: one Paper order acknowledged and persisted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
