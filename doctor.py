"""Local, network-free installation and Paper-configuration diagnostics.

This command never contacts Alpaca, reads broker state, or submits broker actions.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Mapping

from src.utils.env_config import load_effective_environment, secret_is_configured

PAPER_API_BASE_URL = "https://paper-api.alpaca.markets"
REQUIRED_DISTRIBUTIONS = (
    "alpaca-py", "gymnasium", "numpy", "pandas", "pandas-market-calendars",
    "python-dotenv", "stable-baselines3", "textual", "torch",
)


def collect_checks(
    root: Path | None = None,
    *,
    python_version: tuple[int, int] | None = None,
    package_versions: Mapping[str, str | None] | None = None,
    env: Mapping[str, str] | None = None,
    uv_available: bool | None = None,
    platform_system: str | None = None,
    platform_machine: str | None = None,
    conda_prefix: str | None = None,
) -> list[dict[str, str]]:
    """Return deterministic local checks; injectable inputs keep tests offline."""
    root = Path(root or Path(__file__).resolve().parent)
    version = python_version or sys.version_info[:2]
    system = platform_system or platform.system()
    machine = platform_machine or platform.machine()
    conda_prefix = os.environ.get('CONDA_PREFIX', '') if conda_prefix is None else conda_prefix
    if package_versions is None:
        package_versions = {}
        for distribution in REQUIRED_DISTRIBUTIONS:
            try:
                package_versions[distribution] = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                package_versions[distribution] = None
    if uv_available is None:
        uv_available = shutil.which("uv") is not None

    checks: list[dict[str, str]] = []

    def add(status: str, name: str, detail: str) -> None:
        checks.append({"status": status, "name": name, "detail": detail})

    add("PASS" if version == (3, 12) else "FAIL", "Python",
        f"Python {version[0]}.{version[1]} detected; STMAA requires Python 3.12.")
    intel_mac = system == "Darwin" and machine == "x86_64"
    supported = system == "Linux" or (
        system == "Darwin" and machine in {"arm64", "aarch64", "x86_64"}
    )
    add("PASS" if supported else "FAIL", "Platform",
        f"{system} {machine}" if supported else f"unsupported platform: {system} {machine}")
    if intel_mac:
        conda_ok = (
            bool(conda_prefix)
            and Path(conda_prefix).name == "stmaa-intel"
        )
        add("PASS" if conda_ok else "FAIL", "Conda environment",
            "stmaa-intel active" if conda_ok else "activate the stmaa-intel Conda environment")
    for filename in ("pyproject.toml", "uv.lock"):
        exists = (root / filename).is_file()
        add("PASS" if exists else "FAIL", filename, "present" if exists else "missing")
    add("PASS" if uv_available else "FAIL", "uv",
        "available on PATH" if uv_available else "not found on PATH; install uv before setup")

    missing = [name for name in REQUIRED_DISTRIBUTIONS if not package_versions.get(name)]
    add("FAIL" if missing else "PASS", "Runtime dependencies",
        "missing: " + ", ".join(missing) if missing
        else f"{len(REQUIRED_DISTRIBUTIONS)} required distributions installed")
    expected_torch = "2.15.0" if intel_mac else "2.13.0"
    actual_torch = package_versions.get("torch")
    torch_ok = supported and actual_torch == expected_torch
    add("PASS" if torch_ok else "FAIL", "PyTorch",
        f"{actual_torch or 'not installed'} detected; expected {expected_torch}")

    effective_env = (
        load_effective_environment(root, environ=None) if env is None else dict(env)
    )
    env_path = root / ".env"
    if env is None and not env_path.is_file():
        add("WARN", ".env", "not found; run first_run.py or copy .env.example to .env")
    else:
        add("PASS", ".env", "effective configuration loaded")

    raw_mode = effective_env.get("STMAA_TRADING_MODE")
    mode = "paper" if raw_mode is None else raw_mode.strip().lower()
    endpoint = (effective_env.get("ALPACA_BASE_URL") or PAPER_API_BASE_URL).strip().rstrip("/")
    add("PASS" if mode == "paper" else "FAIL", "Trading mode",
        "Paper mode effective (default or configured)" if mode == "paper"
        else "STMAA_TRADING_MODE must be exactly 'paper'")
    add("PASS" if endpoint == PAPER_API_BASE_URL else "FAIL", "Broker endpoint",
        "exact Alpaca Paper endpoint effective (default or configured)"
        if endpoint == PAPER_API_BASE_URL else f"ALPACA_BASE_URL must be exactly {PAPER_API_BASE_URL}")

    credentials_ready = (
        secret_is_configured(effective_env.get("ALPACA_API_KEY"))
        and secret_is_configured(effective_env.get("ALPACA_API_SECRET"))
    )
    add("PASS" if credentials_ready else "WARN", "Paper credentials",
        "both credential fields are populated" if credentials_ready
        else "credentials are missing or placeholders; required only for Alpaca-connected workflows")
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run local STMAA setup diagnostics (no network or broker calls)."
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="repository root (defaults to the directory containing doctor.py)")
    args = parser.parse_args(argv)
    checks = collect_checks(args.root)
    for check in checks:
        print(f"[{check['status']}] {check['name']}: {check['detail']}")
    failures = sum(check["status"] == "FAIL" for check in checks)
    warnings = sum(check["status"] == "WARN" for check in checks)
    print(f"\nDoctor summary: {len(checks) - failures - warnings} passed, {warnings} warnings, {failures} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
