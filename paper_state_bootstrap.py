"""Initialize local state for a verified Alpaca Paper account; never starts trading."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from src.utils.startup_config import load_startup_config


PAPER_ENDPOINT = "https://paper-api.alpaca.markets"


def _state_file_path(root: Path) -> Path:
    configured = os.getenv("STMAA_BROKER_STATE_FILE")
    path = Path(configured).expanduser() if configured else (
        root / "logs" / "execution" / "broker_state.json"
    )
    if not path.is_absolute():
        path = root / path
    return path.resolve(strict=False)


def bootstrap_paper_state(
    *,
    root: Path | None = None,
    executor_factory: Callable | None = None,
) -> dict[str, str | bool]:
    """Create missing local Paper state after verifying the current broker account.

    The only broker operation is BrokerExecutor.get_account_status(), which
    performs a read-only account GET and persists the verified account snapshot.
    Existing state is never overwritten or reinitialized.
    """
    root = Path(root or Path(__file__).resolve().parent).resolve()
    load_dotenv(root / ".env", override=False)
    config = load_startup_config()

    state_file = _state_file_path(root)
    if state_file.exists():
        raise FileExistsError(
            f"Local broker state already exists at {state_file}; "
            "refusing to overwrite it. Run paper_preflight.py instead."
        )

    if executor_factory is None:
        from src.execution.broker_executor import BrokerExecutor

        executor_factory = BrokerExecutor

    executor = executor_factory(
        api_key=config.api_key,
        api_secret=config.api_secret,
        base_url=config.base_url,
        paper_trading=True,
        initial_capital=config.initial_capital,
        configured_symbols=config.tickers,
        risk_limits={
            "max_portfolio_exposure": config.max_portfolio_exposure,
            "max_position_pct": config.max_position_size,
            "max_drawdown": config.max_drawdown,
        },
    )
    actual_state_file = Path(executor.state_file).resolve(strict=False)
    if actual_state_file != state_file:
        raise RuntimeError(
            "Resolved broker-state path differs from the validated target; refusing bootstrap"
        )
    if actual_state_file.exists():
        raise FileExistsError(
            f"Local broker state already exists at {actual_state_file}; "
            "refusing to overwrite it. Run paper_preflight.py instead."
        )

    account = executor.get_account_status()
    if (
        not isinstance(account, dict)
        or account.get("status") != "active"
        or account.get("trading_blocked") is not False
        or account.get("account_data_fresh") is not True
        or account.get("account_identity_verified") is not True
        or not str(account.get("account_id") or "").strip()
    ):
        raise RuntimeError(
            "Alpaca did not return a fresh, active Paper account with a verified account ID; "
            "bootstrap is blocked. Do not delete or replace any state file automatically."
        )
    if not actual_state_file.is_file():
        raise RuntimeError("Verified account response was not persisted to the expected state file")
    try:
        with actual_state_file.open("r", encoding="utf-8") as stream:
            persisted_state = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Persisted Paper state cannot be read as valid JSON") from exc
    if (
        not isinstance(persisted_state, dict)
        or persisted_state.get("account_mode") != "paper"
        or persisted_state.get("account_id") != account["account_id"]
        or persisted_state.get("account_data_fresh") is not True
    ):
        raise RuntimeError(
            "Persisted state does not match the freshly verified Paper account; bootstrap is blocked"
        )

    return {
        "status": "PASS",
        "account_identity_verified": True,
        "state_file": str(actual_state_file),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Initialize missing local Alpaca Paper state using a read-only account GET. "
            "Never submits orders or starts the trading loop."
        )
    )
    parser.parse_args(argv)
    try:
        result = bootstrap_paper_state()
    except Exception as exc:
        print(f"Paper state bootstrap: BLOCKED ({type(exc).__name__}: {exc})")
        return 2

    print("Paper state bootstrap: PASS")
    print("Paper account identity: verified")
    print(f"Local state file: {result['state_file']}")
    print("Broker actions: read-only account GET; no orders or trading loop")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
