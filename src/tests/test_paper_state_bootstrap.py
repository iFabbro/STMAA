import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import paper_state_bootstrap as bootstrap


@pytest.fixture
def configured_bootstrap(monkeypatch):
    config = SimpleNamespace(
        api_key="paper-key",
        api_secret="paper-secret",
        base_url=bootstrap.PAPER_ENDPOINT,
        initial_capital=100000.0,
        tickers=("AAPL", "MSFT"),
        max_portfolio_exposure=0.5,
        max_position_size=0.2,
        max_drawdown=0.15,
    )
    monkeypatch.setattr(bootstrap, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(bootstrap, "load_startup_config", lambda: config)
    monkeypatch.delenv("STMAA_BROKER_STATE_FILE", raising=False)
    return config


def test_bootstrap_persists_verified_paper_identity(configured_bootstrap, tmp_path):
    class FakeExecutor:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.state_file = tmp_path / "logs" / "execution" / "broker_state.json"
            self.state_file.parent.mkdir(parents=True)
            self.state_file.write_text("{}", encoding="utf-8")

        def get_account_status(self):
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps({
                "account_mode": "paper",
                "account_id": "paper-account-id",
                "account_data_fresh": True,
            }), encoding="utf-8")
            return {
                "status": "active",
                "trading_blocked": False,
                "account_data_fresh": True,
                "account_identity_verified": True,
                "account_id": "paper-account-id",
            }

    result = bootstrap.bootstrap_paper_state(
        root=tmp_path, executor_factory=FakeExecutor
    )

    assert result["status"] == "PASS"
    assert result["account_identity_verified"] is True
    assert Path(result["state_file"]).is_file()


def test_bootstrap_refuses_to_overwrite_existing_state(
    configured_bootstrap, tmp_path
):
    state_file = tmp_path / "logs" / "execution" / "broker_state.json"
    state_file.parent.mkdir(parents=True)
    state_file.write_text("preserve", encoding="utf-8")

    def unexpected_executor(**kwargs):
        pytest.fail("executor must not be constructed when state already exists")

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        bootstrap.bootstrap_paper_state(
            root=tmp_path, executor_factory=unexpected_executor
        )

    assert state_file.read_text(encoding="utf-8") == "preserve"


def test_bootstrap_blocks_unverified_account_identity(
    configured_bootstrap, tmp_path
):
    class FakeExecutor:
        def __init__(self, **kwargs):
            self.state_file = tmp_path / "logs" / "execution" / "broker_state.json"

        def get_account_status(self):
            self.state_file.parent.mkdir(parents=True)
            self.state_file.write_text("{}", encoding="utf-8")
            return {
                "status": "active",
                "trading_blocked": False,
                "account_data_fresh": True,
                "account_identity_verified": False,
                "account_id": None,
            }

    with pytest.raises(RuntimeError, match="verified account ID"):
        bootstrap.bootstrap_paper_state(
            root=tmp_path, executor_factory=FakeExecutor
        )


def test_bootstrap_does_not_construct_executor_when_config_is_invalid(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(bootstrap, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        bootstrap,
        "load_startup_config",
        lambda: (_ for _ in ()).throw(ValueError("Paper configuration invalid")),
    )

    def unexpected_executor(**kwargs):
        pytest.fail("executor must not be constructed for invalid configuration")

    with pytest.raises(ValueError, match="Paper configuration invalid"):
        bootstrap.bootstrap_paper_state(
            root=tmp_path, executor_factory=unexpected_executor
        )
