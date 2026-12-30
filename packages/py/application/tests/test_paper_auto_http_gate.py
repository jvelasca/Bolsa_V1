"""Ciclo I3 — HTTP paper_auto fail-closed sin thaw."""

from __future__ import annotations

import pytest

from bolsa_application.paper_auto_http_gate import (
    PAPER_AUTO_ENV_BLOCKED,
    PaperAutoEnvBlockedError,
    require_http_paper_auto_env,
    require_paper_auto_execute,
    require_paper_auto_protective_exit,
)
from bolsa_domain.operating_book import default_operating_book, normalize_operating_book


def test_inform_alert_live_auto_skip_env_gate():
    require_http_paper_auto_env("inform_only")
    require_http_paper_auto_env("alert")
    require_http_paper_auto_env("live_auto")
    require_http_paper_auto_env(None)
    require_http_paper_auto_env("")


def test_paper_auto_blocked_without_env(monkeypatch):
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    with pytest.raises(PaperAutoEnvBlockedError) as exc:
        require_http_paper_auto_env("paper_auto")
    assert str(exc.value) == PAPER_AUTO_ENV_BLOCKED


def test_paper_auto_allowed_with_env(monkeypatch):
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    require_http_paper_auto_env("paper_auto")


class _Acct:
    id = "acc-1"
    type = "simulated"
    status = "active"
    is_default = True


def test_require_execute_denies_missing_account(monkeypatch):
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    with pytest.raises(PaperAutoEnvBlockedError):
        require_paper_auto_execute("paper_auto", account=None, settings={})


def test_require_execute_allows_armed_book(monkeypatch):
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    require_paper_auto_execute(
        "paper_auto",
        account=_Acct(),
        settings={"operatingBook": book},
    )


def test_protective_exit_allows_semi_when_env_on(monkeypatch):
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    require_paper_auto_protective_exit(
        "paper_auto",
        account=_Acct(),
        settings={"operatingBook": default_operating_book()},
    )


def test_protective_exit_denied_when_env_off(monkeypatch):
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    with pytest.raises(PaperAutoEnvBlockedError):
        require_paper_auto_protective_exit(
            "paper_auto",
            account=_Acct(),
            settings={"operatingBook": default_operating_book()},
        )


def test_require_execute_denies_unverified_kill(monkeypatch):
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    with pytest.raises(PaperAutoEnvBlockedError):
        require_paper_auto_execute(
            "paper_auto",
            account=_Acct(),
            settings={"operatingBook": book},
            kill_switch_verified=False,
        )
