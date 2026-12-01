from __future__ import annotations

from doctor import REQUIRED_DISTRIBUTIONS, collect_checks


def _root(tmp_path, *, env_text=None, lock=True):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    if lock:
        (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    if env_text is not None:
        (tmp_path / ".env").write_text(env_text, encoding="utf-8")
    return tmp_path


def _versions(torch_version="2.15.0"):
    versions = {name: "1.0.0" for name in REQUIRED_DISTRIBUTIONS}
    versions["torch"] = torch_version
    return versions


def _statuses(checks):
    return {check["name"]: check["status"] for check in checks}


def test_doctor_accepts_locked_python312_paper_setup(tmp_path):
    root = _root(
        tmp_path,
        env_text=(
            "STMAA_TRADING_MODE=paper\n"
            "ALPACA_BASE_URL=https://paper-api.alpaca.markets\n"
            "ALPACA_API_KEY=paper-key\n"
            "ALPACA_API_SECRET=paper-secret\n"
        ),
    )
    checks = collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        uv_available=True,
        platform_system="Darwin", platform_machine="x86_64",
        conda_prefix="/opt/conda/envs/stmaa-intel",
    )
    assert set(_statuses(checks).values()) == {"PASS"}


def test_doctor_fails_closed_for_non_paper_mode_or_endpoint(tmp_path, monkeypatch):
    for name in ("STMAA_TRADING_MODE", "ALPACA_BASE_URL", "ALPACA_API_KEY", "ALPACA_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
    root = _root(
        tmp_path,
        env_text=(
            "STMAA_TRADING_MODE=live\n"
            "ALPACA_BASE_URL=https://api.alpaca.markets\n"
        ),
    )
    statuses = _statuses(collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        uv_available=True,
    ))
    assert statuses["Trading mode"] == "FAIL"
    assert statuses["Broker endpoint"] == "FAIL"


def test_doctor_fails_for_unsupported_python_and_missing_lock(tmp_path):
    root = _root(tmp_path, lock=False)
    statuses = _statuses(collect_checks(
        root, python_version=(3, 13), package_versions=_versions(),
        env={}, uv_available=True,
    ))
    assert statuses["Python"] == "FAIL"
    assert statuses["uv.lock"] == "FAIL"


def test_doctor_reports_missing_dependencies(tmp_path):
    root = _root(tmp_path, lock=True)
    versions = _versions()
    versions["torch"] = None
    statuses = _statuses(collect_checks(
        root, python_version=(3, 12), package_versions=versions,
        uv_available=True,
    ))
    assert statuses["Runtime dependencies"] == "FAIL"


def test_doctor_warns_when_env_or_credentials_are_not_ready(tmp_path, monkeypatch):
    for name in ("STMAA_TRADING_MODE", "ALPACA_BASE_URL", "ALPACA_API_KEY", "ALPACA_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
    root = _root(tmp_path)
    checks = collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        uv_available=True,
    )
    assert _statuses(checks)[".env"] == "WARN"

    (root / ".env").write_text(
        "STMAA_TRADING_MODE=paper\n"
        "ALPACA_BASE_URL=https://paper-api.alpaca.markets\n",
        encoding="utf-8",
    )
    checks = collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        uv_available=True,
    )
    assert _statuses(checks)["Paper credentials"] == "WARN"
    assert all("paper-key" not in check["detail"] for check in checks)


def test_doctor_fails_when_uv_is_unavailable(tmp_path):
    root = _root(tmp_path, lock=True)
    statuses = _statuses(collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        uv_available=False,
    ))
    assert statuses["uv"] == "FAIL"


def test_doctor_rejects_explicitly_empty_trading_mode(tmp_path):
    root = _root(tmp_path)
    statuses = _statuses(collect_checks(
        root, python_version=(3, 12), package_versions=_versions(),
        env={"STMAA_TRADING_MODE": "", "ALPACA_API_KEY": "paper-key",
             "ALPACA_API_SECRET": "paper-secret"},
        uv_available=True,
    ))
    assert statuses["Trading mode"] == "FAIL"


def test_doctor_accepts_macos_apple_silicon(tmp_path):
    statuses = _statuses(collect_checks(
        _root(tmp_path), python_version=(3, 12),
        package_versions=_versions("2.13.0"), env={},
        uv_available=True, platform_system="Darwin",
        platform_machine="arm64",
    ))
    assert statuses["Platform"] == "PASS"
    assert statuses["PyTorch"] == "PASS"


def test_doctor_rejects_intel_without_stmaa_conda(tmp_path):
    statuses = _statuses(collect_checks(
        _root(tmp_path), python_version=(3, 12),
        package_versions=_versions(), env={}, uv_available=True,
        platform_system="Darwin", platform_machine="x86_64",
        conda_prefix="/opt/conda/envs/base",
    ))
    assert statuses["Conda environment"] == "FAIL"


def test_doctor_rejects_unsupported_platform(tmp_path):
    statuses = _statuses(collect_checks(
        _root(tmp_path), python_version=(3, 12),
        package_versions=_versions("2.13.0"), env={},
        uv_available=True, platform_system="Windows",
        platform_machine="AMD64",
    ))
    assert statuses["Platform"] == "FAIL"
    assert statuses["PyTorch"] == "FAIL"
