"""Execute AUTO virtual: el libro bloquea; PAPER_D_EXECUTE sigue siendo el candado."""

from __future__ import annotations

from dataclasses import dataclass

from bolsa_application.virtual_auto_execute import evaluate_virtual_auto_execute
from bolsa_domain.operating_book import default_operating_book, normalize_operating_book


@dataclass
class _Acct:
    id: str
    type: str = "simulated"
    status: str = "active"
    is_default: bool = True


def test_legacy_without_book_requires_env(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), {})
    assert d.legacy is True
    assert d.allowed is False


def test_legacy_with_env_allows(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    monkeypatch.delenv("PAPER_D_ACCOUNT_ID", raising=False)
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), {})
    assert d.allowed is True
    assert d.legacy is True


def test_semi_never_auto_executes(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    settings = {"operatingBook": default_operating_book()}
    d = evaluate_virtual_auto_execute(_Acct("acc-1"), settings)
    assert d.allowed is False
    assert d.reason == "account_not_auto"


def test_armed_auto_simulated_does_not_allow_without_env(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_D_EXECUTE", raising=False)
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(_Acct("acc-auto"), {"operatingBook": book})
    assert d.allowed is False
    assert d.reason == "legacy_env_off"


def test_armed_auto_active_simulated_allows_with_env(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(_Acct("acc-auto"), {"operatingBook": book})
    assert d.allowed is True
    assert d.reason == "virtual_auto"


def test_auto_blocked_when_not_active_account(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-auto", is_default=False),
        {"operatingBook": book},
    )
    assert d.allowed is False
    assert d.reason == "not_active"


def test_auto_blocked_for_non_simulated() -> None:
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-paper", type="paper"),
        {"operatingBook": book},
    )
    assert d.allowed is False
    assert d.reason == "not_simulated"


def test_kill_switch_blocks_virtual_auto() -> None:
    book = normalize_operating_book({"mode": "auto", "autoArmed": True})
    d = evaluate_virtual_auto_execute(
        _Acct("acc-auto"),
        {"operatingBook": book},
        kill_switch_on=True,
    )
    assert d.allowed is False
    assert d.reason == "kill_switch"
